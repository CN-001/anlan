from pathlib import Path
import ctypes as c, tempfile, os, subprocess
lib=c.CDLL(str(Path("build/hecdss.dll").resolve()))
lib.hec_dss_set_value(b"mlvl",0)
def ok(rc):
    if rc!=0:raise RuntimeError("hecdss return "+str(rc))
p=b"/CHECK/STATION/FLOW//IR-Month/OBS/"
with tempfile.TemporaryDirectory() as d:
    worker=Path("build/dss7.exe").resolve()
    src=Path(d)/"in.dss";dst=Path(d)/"out.dss"
    f=c.c_void_p()
    ok(lib.hec_dss_open(str(src).encode("ascii"),c.byref(f)))
    ticks=(c.c_int*3)(60,72,91)
    values=(c.c_double*3)(1.25,7.5,2)
    flags=(c.c_int*3)(3,7,1)
    notes=b"first\0\0third\0"
    ok(lib.hec_dss_tsStoreIrregular(f,p,b"01JAN2020",ticks,60,values,3,flags,3,notes,len(notes),0,b"CFS",b"INST-VAL",b"UTC",0))
    ok(lib.hec_dss_close(f))
    subprocess.run([worker,"events",src,p.decode(),"2020-01-01T00:00","2020-01-02T00:00",dst],check=True)
    ok(lib.hec_dss_open(str(dst).encode("ascii"),c.byref(f)))
    n=c.c_int();base=c.c_int();gran=c.c_int()
    labels=c.create_string_buffer(768)
    units,kind,zone=[c.create_string_buffer(128) for _ in range(3)]
    q=(c.c_int*3)()
    ok(lib.hec_dss_tsRetrieve(f,p,b"01JAN2020",b"0000",b"02JAN2020",b"0000",ticks,values,3,labels,256,c.byref(n),q,1,c.byref(base),c.byref(gran),units,128,kind,128,zone,128))
    ok(lib.hec_dss_close(f))
    actual=[labels.raw[i:i+256].split(b"\0")[0] for i in (0,256,512)]
    if n.value!=3 or list(q)!=[3,7,1] or actual!=[b"first",b"",b"third"]:raise RuntimeError((list(q),actual))
    print("flags + notes PASS")

    reg=b"/TEST/Q/FLOW//1Hour/OBS/"
    ok(lib.hec_dss_open(str(src).encode("ascii"),c.byref(f)))
    ok(lib.hec_dss_tsStoreRegular(f,reg,b"01JAN2020",b"0100",values,3,flags,3,notes,len(notes),0,b"CFS",b"INST-VAL",b"UTC",0))
    ok(lib.hec_dss_close(f))
    plan=Path(d)/"quality.tsv"
    plan.write_text("regular\tin.dss\t"+reg.decode()+"\t2020-01-01T01:00\t2020-01-01T03:00","utf8")
    result=Path(d)/"regular.dss"
    subprocess.run([worker,"batch",plan,result],check=True)
    ok(lib.hec_dss_open(str(result).encode("ascii"),c.byref(f)))
    labels=c.create_string_buffer(768)
    q=(c.c_int*3)()
    ok(lib.hec_dss_tsRetrieve(f,reg,b"01JAN2020",b"0100",b"01JAN2020",b"0300",ticks,values,3,labels,256,c.byref(n),q,1,c.byref(base),c.byref(gran),units,128,kind,128,zone,128))
    ok(lib.hec_dss_close(f))
    actual=[labels.raw[i:i+256].split(b"\0")[0] for i in (0,256,512)]
    if n.value!=3 or list(q)!=[3,7,1] or actual!=[b"first",b"",b"third"]:raise RuntimeError((list(q),actual))
