"""Use the installed ArcGIS Desktop Python 2 interpreter on an isolated copy."""
from pathlib import Path
import tempfile,subprocess,sys,shutil,json,sqlite3,math
from contextlib import closing
script="""import arcpy,json,sys
p=sys.argv[1]
print(p,arcpy.Exists(p))
arcpy.env.workspace=__import__('os').path.dirname(p)
print(arcpy.ListFeatureClasses())
p=arcpy.MakeFeatureLayer_management(p,'world_layer').getOutput(0)
d=arcpy.Describe(p)
print(d.dataType)
b=d.extent
with arcpy.da.SearchCursor(p,['SHAPE@']) as cursor:
    vertices=parts=holes=0
    for r in cursor:
        vertices+=r[0].pointCount
        parts+=r[0].partCount
        holes+=sum(pt is None for part in r[0] for pt in part)
data=dict(version=arcpy.GetInstallInfo()['Version'],shape_records=int(arcpy.GetCount_management(p)[0]),
          outer_rings=parts,inner_rings=holes,parts=parts+holes,vertices=vertices,actual_xmin=b.XMin,actual_ymin=b.YMin,actual_xmax=b.XMax,actual_ymax=b.YMax)
with open(sys.argv[2],'w') as f:json.dump(data,f)
"""
with tempfile.TemporaryDirectory() as t:
    root=Path(t)
    source=shutil.copytree('fixtures/GIS/world/raw',root/'gis')
    for item in list(source.iterdir()):item.rename(source/('world'+item.suffix))
    subprocess.run(['build/hydro.exe','import',source,root/'gis.db'],check=True)
    with closing(sqlite3.connect(root/'gis.db')) as db:
        fields=dict(db.execute("select key,value from metadata where id like '%.shp'"))
    (source/'world.cpg').write_text('1252')
    (root/'arc.py').write_text(script)
    subprocess.run([sys.argv[1],root/'arc.py',next(source.glob('*.shp')),root/'arc.json'],check=True,timeout=120)
    arc=json.loads((root/'arc.json').read_text())
    report={k:dict(native=float(fields[k]),arc=v) for k,v in arc.items() if k!='version'}
    print(arc,report)
    dest=Path(sys.argv[2] if len(sys.argv)>2 else 'build/M18');dest.mkdir(exist_ok=True)
    (dest/'arc.json').write_text(json.dumps(dict(version=arc['version'],fields=report),indent=2))
    if any(not math.isclose(v['native'],v['arc'],rel_tol=0,abs_tol=1e-7) for v in report.values()):
        raise RuntimeError('ArcGIS difference')
