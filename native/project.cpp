#include "project.hpp"
#include "core.hpp"
#include "steady.hpp"
#include <winsqlite/winsqlite3.h>
#include <fstream>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <algorithm>
#include <set>
#include <map>
#include <charconv>
#include <array>
#include <cmath>
#include <windows.h>
namespace hydro {
namespace fs=std::filesystem;
using namespace std;
static string utf(const fs::path& p){
    auto s=p.generic_u8string();
    return {reinterpret_cast<const char*>(s.data()),s.size()};
}
static string lower(string s){
    for(auto& c:s) if(c>='A'&&c<='Z') c+=32;
    return s;
}
static string trim(string s){
    auto i=s.find_first_not_of(" \t\r\"");
    if(i==string::npos)return {};
    return s.substr(i,s.find_last_not_of(" \t\r\"")-i+1);
}
struct DB {
    sqlite3* db=nullptr;
    DB(const fs::path& file,bool read){
        if(sqlite3_open_v2(utf(file).c_str(),&db,read?SQLITE_OPEN_READONLY:SQLITE_OPEN_READWRITE,nullptr)){
            sqlite3_close(db);throw runtime_error("open project");
        }
    }
    ~DB(){sqlite3_close(db);}
    void exec(const char* sql, int(*cb)(void*,int,char**,char**)=nullptr){
        if(sqlite3_exec(db,sql,cb,nullptr,nullptr))throw runtime_error(sqlite3_errmsg(db));
    }
    void insert(const char* sql,initializer_list<string> args,const char* data=nullptr,int bytes=0){
        sqlite3_stmt* raw=nullptr;
        if(sqlite3_prepare_v2(db,sql,-1,&raw,nullptr))throw runtime_error(sqlite3_errmsg(db));
        unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> stmt(raw,sqlite3_finalize);
        int i=1;
        for(auto& a:args) if(sqlite3_bind_text(raw,i++,a.c_str(),-1,SQLITE_STATIC)) throw runtime_error("bind");
        if(data&&sqlite3_bind_blob(raw,i,data,bytes,SQLITE_STATIC))throw runtime_error("blob");
        if(sqlite3_step(raw)!=SQLITE_DONE)throw runtime_error(sqlite3_errmsg(db));
    }
};
static fs::path from_utf(const string& s){
    return fs::path(u8string(s.begin(),s.end()));
}
static double flow_csv(const fs::path&);
struct Entry {string name,type="opaque";vector<string> refs;string title;string manager;vector<pair<string,string>> metadata;};
// Preserve bytes in SQLite. Decode only for reference resolution.
static string decode(const string& text){
    if(text.empty())return {};
    if(text.size()>INT_MAX)throw runtime_error("oversize line");
    const auto n=static_cast<int>(text.size());
    if(MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,text.data(),n,nullptr,0))return text;
    int count=MultiByteToWideChar(54936,MB_ERR_INVALID_CHARS,text.data(),n,nullptr,0);
    if(count<=0)throw runtime_error("expected UTF-8 or GB18030");
    wstring out(count,0);
    if(!MultiByteToWideChar(54936,MB_ERR_INVALID_CHARS,text.data(),n,out.data(),count))throw runtime_error("decode");
    int size=WideCharToMultiByte(CP_UTF8,0,out.data(),count,nullptr,0,nullptr,nullptr);
    string result(size,0);
    if(!WideCharToMultiByte(CP_UTF8,0,out.data(),count,result.data(),size,nullptr,nullptr))throw runtime_error("encode");
    return result;
}
#include "interchange.hpp"
static Entry parse(const string& name,const fs::path& path){
    Entry e{name,"opaque",{},{},{},{}};
    const string ext=lower(utf(path.extension())),stem=utf(path.stem());
    ifstream in(path,ios::binary);
    if(!in)throw runtime_error("read "+name);
    if(lower(name).ends_with(".flow.csv")){
        e.type="flow";return e;
    }
    if(ext==".dbf"){
        unsigned char h[32]{};
        if(!in.read(reinterpret_cast<char*>(h),32))return e;
        uint32_t n{};uint16_t header{},width{};
        memcpy(&n,h+4,4);memcpy(&header,h+8,2);memcpy(&width,h+10,2);
        if(header<33||width<1||header+uint64_t(n)*width>fs::file_size(path))return e;
        e.type="DBF";e.metadata.emplace_back("dbf_records",to_string(n));
        e.metadata.emplace_back("record_bytes",to_string(width));
        if((header-33)%32==0){
            unsigned offset=1;
            bool valid=true;
            for(int j=0;j<(header-33)/32;j++){
                if(!in.read(reinterpret_cast<char*>(h),32))throw runtime_error("short DBF descriptor");
                string key="dbf.field."+to_string(j)+".";
                auto field=string(reinterpret_cast<char*>(h),strnlen(reinterpret_cast<char*>(h),11));
                if(field.empty()||!h[16]||h[11]<32||h[11]>126){valid=false;break;}
                e.metadata.emplace_back(key+"name",decode(field));
                e.metadata.emplace_back(key+"type",string(1,char(h[11])));
                e.metadata.emplace_back(key+"offset",to_string(offset));
                e.metadata.emplace_back(key+"width",to_string(h[16]));
                e.metadata.emplace_back(key+"decimals",to_string(h[17]));
                offset+=h[16];
            }
            e.metadata.emplace_back("dbf_layout",valid&&in.get()==13&&offset==width?"ok":"invalid");
        }else e.metadata.emplace_back("dbf_layout","unsupported");
        return e;
    }
    if(ext==".shx"){
        unsigned char h[100]{};
        if(!in.read(reinterpret_cast<char*>(h),100))return e;
        auto size=fs::file_size(path);
        if(h[0]||h[1]||h[2]!=39||h[3]!=10||(size-100)%8)return e;
        e.type="SHX";e.metadata.emplace_back("index_records",to_string((size-100)/8));
        return e;
    }
    if(ext==".shp"){
        unsigned char h[100]{};
        in.read(reinterpret_cast<char*>(h),100);
        auto be=[&](int i){return (uint64_t(h[i])<<24)|(h[i+1]<<16)|(h[i+2]<<8)|h[i+3];};
        if(!in||be(0)!=9994||be(24)*2!=fs::file_size(path))throw runtime_error("bad SHP "+name);
        e.type="Shapefile";
        auto le=[&](int i){int v;memcpy(&v,h+i,4);return v;};
        if(le(28)!=1000)throw runtime_error("SHP version");
        e.metadata.emplace_back("shape_type",to_string(le(32)));
        for(int i=0;i<4;i++){
            double x;memcpy(&x,h+36+i*8,8);
            if(!isfinite(x))throw runtime_error("invalid extent");
            ostringstream os;os<<setprecision(17)<<x;
            e.metadata.emplace_back(array{"xmin","ymin","xmax","ymax"}[i],os.str());
        }
        uint64_t remaining=fs::file_size(path)-100,records=0,vertices=0,parts=0;
        const auto shape=le(32);
        array<double,4> bounds{};
        uint64_t unclosed=0,outer=0,holes=0;
        while(remaining){
            if(remaining<12||!in.read(reinterpret_cast<char*>(h),8))throw runtime_error("SHP record header");
            auto bytes=be(4)*2;
            if(bytes<4||bytes>remaining-8)throw runtime_error("SHP record size");
            if(!in.read(reinterpret_cast<char*>(h),4))throw runtime_error("SHP geometry type");
            int kind=le(0);
            if(kind!=0&&kind!=shape)throw runtime_error("SHP mixed types");
            if(kind==5||kind==3){
                if(bytes<44||!in.read(reinterpret_cast<char*>(h+4),40))throw runtime_error("short geometry");
                int runs=le(36),points=le(40);
                if(runs<=0||points<runs||44+4LL*runs+16LL*points!=int64_t(bytes))throw runtime_error("SHP layout");
                vector<int> starts;starts.reserve(runs);
                int prev=-1;
                for(int j=0;j<runs;j++){
                    int offset=0;
                    if(!in.read(reinterpret_cast<char*>(&offset),4)||offset<=prev||offset>=points||(!j&&offset))
                        throw runtime_error("SHP part index");
                    starts.push_back(offset);prev=offset;
                }
                starts.push_back(points);
                for(int j=0;j<runs;j++){
                    array<double,2> first{},xy{},prevPoint{};
                    double signedArea=0;
                    for(int k=starts[j];k<starts[j+1];k++){
                        if(!in.read(reinterpret_cast<char*>(xy.data()),16)||!isfinite(xy[0])||!isfinite(xy[1]))
                            throw runtime_error("invalid SHP coordinates");
                        if(k==starts[j])first=xy;
                        else signedArea+=(prevPoint[0]-first[0])*(xy[1]-first[1])-(prevPoint[1]-first[1])*(xy[0]-first[0]);
                        prevPoint=xy;
                        if(!vertices)bounds={xy[0],xy[1],xy[0],xy[1]};
                        for(int axis=0;axis<2;axis++){
                            bounds[axis]=(std::min)(bounds[axis],xy[axis]);
                            bounds[axis+2]=(std::max)(bounds[axis+2],xy[axis]);
                        }
                        ++vertices;
                    }
                    if(kind==5){
                        if(xy!=first||starts[j+1]-starts[j]<4||!isfinite(signedArea)||signedArea==0)++unclosed;
                        else if(signedArea<0)++outer;
                        else ++holes;
                    }
                }
                parts+=runs;
            }else in.seekg(static_cast<streamoff>(bytes-4),ios::cur);
            if(!in)throw runtime_error("SHP record");
            remaining-=bytes+8;
            ++records;
        }
        e.metadata.emplace_back("shape_records",to_string(records));
        if(shape==3||shape==5){
            e.metadata.emplace_back("vertices",to_string(vertices));
            e.metadata.emplace_back("parts",to_string(parts));
            if(shape==5){
                e.metadata.emplace_back("invalid_rings",to_string(unclosed));
                e.metadata.emplace_back("outer_rings",to_string(outer));
                e.metadata.emplace_back("inner_rings",to_string(holes));
            }
            if(vertices)for(int i=0;i<4;++i){
                ostringstream os;os<<setprecision(17)<<bounds[i];
                e.metadata.emplace_back(array{"actual_xmin","actual_ymin","actual_xmax","actual_ymax"}[i],os.str());
            }
        }
        for(auto s:{".dbf",".shx",".prj"})e.refs.push_back(stem+s);
        return e;
    }
    if(ext==".dss"){
        unsigned char header[20]{};
        if(in.read(reinterpret_cast<char*>(header),20)&&memcmp(header,"ZDSS",4)==0){
            e.type="HEC-DSS";
            if(header[16]=='6'||header[16]=='7')e.metadata.emplace_back("header_version",string(1,char(header[16])));
        }
        return e;
    }
    if(ext.size()==4&&ext[1]=='f'&&isdigit((unsigned char)ext[2])&&isdigit((unsigned char)ext[3])){
        string first;
        if(getline(in,first)&&lower(trim(first)).starts_with("flow title="))e.type="RAS-flow";
        return e;
    }
    if(ext.size()==4&&ext[1]=='u'&&isdigit((unsigned char)ext[2])&&isdigit((unsigned char)ext[3])){
        string row;
        if(!getline(in,row)||!lower(trim(row)).starts_with("flow title="))return e;
        e.type="RAS-unsteady";
        while(getline(in,row)){
            auto pos=row.find('=');
            if(pos==string::npos)continue;
            auto k=lower(trim(row.substr(0,pos)));
            if(k=="boundary location"||k=="interval"||k=="flow hydrograph"||k=="stage hydrograph"||k=="initial flow loc")
                e.metadata.emplace_back("unsteady."+k,trim(decode(row.substr(pos+1))));
        }
        return e;
    }
    const bool geometry=ext.size()==4&&ext[1]=='g'&&isdigit((unsigned char)ext[2])&&isdigit((unsigned char)ext[3]);
    const bool plan=ext.size()==4&&ext[1]=='p'&&isdigit((unsigned char)ext[2])&&isdigit((unsigned char)ext[3]);
    const bool component=ext==".gage"||ext==".met"||ext==".basin"||ext==".run"||ext==".control";
    if(!geometry&&!plan&&!component&&ext!=".hms"&&ext!=".prj")return e;
    if(component)e.type="HMS-component";
    string line;
    while(getline(in,line)){
        if(line.starts_with("\xef\xbb\xbf"))line.erase(0,3);
        line=trim(decode(line));
        if(line.empty())continue;
        auto l=lower(line);
        if(ext==".prj"&&(l.starts_with("geogcs[")||l.starts_with("projcs[")||l.starts_with("projcrs[")||l.starts_with("geogcrs[")||l.starts_with("local_cs["))){
            e.type="GIS-WKT";break;
        }
        if(ext==".prj"&&(l=="si units"||l=="english units")) e.metadata.emplace_back("unit_system",l);
        const bool hms=ext==".hms"||component;
        if(plan&&(l=="subcritical flow"||l=="supercritical flow"||l=="mixed flow"))e.metadata.emplace_back("flow_regime",l);
        auto i=line.find(hms?':':'=');
        if(i==string::npos)continue;
        auto key=trim(l.substr(0,i)),val=trim(line.substr(i+1));
        if(ext==".basin"&&(key=="subbasin"||key=="area"||key=="downstream"||key=="lossrate"||key=="transform"||key=="curve number"||key=="lag"||key=="unit system"||key=="percent impervious area"||key=="time of concentration"||key=="storage coefficient"||key=="gw-1 initial baseflow"||key=="gw-2 initial baseflow"||key=="baseflow"||key=="recession factor"||key=="initial baseflow"||key=="initial loss"||key=="constant rate"||key=="muskingum k"||key=="muskingum x"||key=="routing"||
            key=="route"||key=="number of reaches"||key=="storage outflow table name"||key=="muskingum steps"||
            key=="reach"||key=="reservoir"||key=="junction"||key=="source"||key=="sink"||key=="diversion"||key=="initial gw1 storage percent"||key=="initial gw2 storage percent"||
            key.starts_with("groundwater 1 ")||key.starts_with("groundwater 2 ")))
            e.metadata.emplace_back("basin."+key,val);
        if(ext==".control"&&(key=="start date"||key=="end date"||key=="start time"||key=="end time"||key=="time interval"))
            e.metadata.emplace_back("control."+key,val);
        if(ext==".hms"&&key=="project"){e.type="HEC-HMS";e.title=lower(val);}
        if(ext==".gage"&&key=="gage manager")e.manager=lower(val);
        if(ext==".prj"&&key=="proj title")e.type="HEC-RAS";
        if(plan&&key=="plan title")e.type="RAS-plan";
        if(geometry&&key=="geom title")e.type="RAS-geometry";
        if(val.empty())continue;
        if(hms&&(key=="gage"||key=="dss pathname"||key=="version"||key=="time zone id"||key=="project"))
            e.metadata.emplace_back(key,val);
        if(plan&&(key=="friction slope method"||key=="simulation date"||key=="unet froude limit"||key=="unet froude power"||key=="unet froude reduction"||key=="computation interval"||key=="output interval"))e.metadata.emplace_back(key,val);
        if(!hms&&(key=="geom title"||key=="program version"||key=="proj title"||key=="plan title"||key=="current plan"||key=="river reach"||key=="type rm length l ch r"))
            e.metadata.emplace_back(key,val);
        if(hms){
            // Whitelist physical file fields only. DSS Pathname is a record key.
            string field,token;
            istringstream tokens(key);
            while(tokens>>token){if(!field.empty())field+=' ';field+=token;}
            if(field=="filename"||field=="file name"||field=="dss file"||
               field=="dss filename"||field=="dss file name"||field=="map file name"){
                if(find(e.refs.begin(),e.refs.end(),val)==e.refs.end())e.refs.push_back(val);
            }
        }
        if(!hms&&(key=="plan file"||key=="geom file"||key=="flow file"||key=="unsteady file"))
            e.refs.push_back(stem+"."+val);
    }
    if(in.bad())throw runtime_error("read failure");
    if(ext==".hms"&&e.type=="opaque")throw runtime_error("invalid HMS header");
    if(e.type=="opaque")e.refs.clear();
    return e;
}
void import_project(const fs::path& root,const fs::path& file){
    if(!fs::is_directory(root)) throw runtime_error("not directory");
    auto relative=fs::weakly_canonical(file).lexically_relative(fs::canonical(root));
    if(!relative.empty()&&*relative.begin()!="..")throw runtime_error("database must be outside input");
    auto handle=CreateFileW(file.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(handle==INVALID_HANDLE_VALUE)throw runtime_error("output exists or inaccessible");
    CloseHandle(handle);
    try{
        DB db(file,false);
        db.exec("PRAGMA foreign_keys=ON; BEGIN; PRAGMA user_version=4;"
          "CREATE TABLE files(id TEXT PRIMARY KEY,name TEXT,type TEXT);"
          "CREATE TABLE metadata(id TEXT REFERENCES files(id),seq INTEGER,key TEXT,value TEXT,PRIMARY KEY(id,seq));"
          "CREATE TABLE scenarios(id TEXT PRIMARY KEY);INSERT INTO scenarios VALUES('base');"
          "CREATE TABLE objects(id TEXT PRIMARY KEY REFERENCES files(id),kind TEXT,scenario TEXT REFERENCES scenarios(id));"
          "CREATE TABLE runs(id INTEGER PRIMARY KEY,object TEXT REFERENCES objects(id),algorithm TEXT,total REAL,unit TEXT);"
          "CREATE TABLE chunks(id TEXT,seq INTEGER,data BLOB,PRIMARY KEY(id,seq)) WITHOUT ROWID;"
          "CREATE TABLE links(src TEXT,dst TEXT,status TEXT,raw TEXT);CREATE INDEX by_src ON links(src);");
        exchange::schema(db);
        vector<Entry> entries;
        set<string> names;
        vector<char> buffer(1024*1024);
        for(auto it=fs::recursive_directory_iterator(root);it!=fs::recursive_directory_iterator();++it){
            const auto& f=*it;
            auto attributes=GetFileAttributesW(f.path().c_str());
            if(attributes==INVALID_FILE_ATTRIBUTES) throw runtime_error("read attributes");
            if(attributes&FILE_ATTRIBUTE_REPARSE_POINT){it.disable_recursion_pending();continue;}
            if(f.is_symlink()||!f.is_regular_file())continue;
            auto name=utf(f.path().lexically_relative(root)),key=lower(name);
            if(!names.insert(key).second)throw runtime_error("duplicate file");
            auto e=parse(name,f.path());
            db.insert("INSERT INTO files VALUES(?,?,?)",{key,name,e.type});
            exchange::extract(db,key,f.path(),e.type,e);
            const string kind=e.type=="flow"?"series":e.type=="Shapefile"?"layer":
                e.type=="HEC-RAS"||e.type=="RAS-plan"||e.type=="HEC-HMS"?"plan":"file";
            db.insert("INSERT INTO objects VALUES(?,?,'base')",{key,kind});
            int field=0;
            for(const auto& [k,v]:e.metadata)db.insert("INSERT INTO metadata VALUES(?,?,?,?)",{key,to_string(field++),k,v});
            if(kind=="series"){
                ostringstream out;
                out<<setprecision(17)<<flow_csv(f.path());
                db.insert("INSERT INTO runs(object,algorithm,total,unit) VALUES(?,?,?,'m3')",{key,flow_volume().version,out.str()});
            }
            ifstream in(f.path(),ios::binary);
            if(!in)throw runtime_error("open source");
            int seq=0;
            while(in.read(buffer.data(),buffer.size())||in.gcount())
                db.insert("INSERT INTO chunks VALUES(?,?,?)",{key,to_string(seq++)},buffer.data(),int(in.gcount()));
            if(in.bad())throw runtime_error("read failed");
            entries.push_back(move(e));
        }
        unordered_map<string,string> managers;
        for(const auto& e:entries)if(!e.manager.empty()) managers.emplace(lower(e.name),e.manager);
        for(auto& e:entries){
            if(e.type!="HEC-HMS"||e.title.empty())continue;
            auto candidate=from_utf(e.name);
            candidate.replace_extension(".gage");
            auto m=managers.find(lower(utf(candidate)));
            if(m!=managers.end()&&m->second==e.title){
                auto name=utf(candidate.filename());
                if(none_of(e.refs.begin(),e.refs.end(),[&](const string& r){return lower(r)==lower(name);}))
                    e.refs.push_back(name);
            }
        }
        for(auto& e:entries)for(auto raw:e.refs){
            string dst=raw,status;
            replace(dst.begin(),dst.end(),'\\','/');
            if(dst.starts_with('/')||dst.find(':')!=string::npos)status="external";
            else{
                dst=lower(utf((from_utf(e.name).parent_path()/from_utf(dst)).lexically_normal()));
                if(dst==".."||dst.starts_with("../"))status="outside";
                else status=names.contains(dst)?"ok":"missing";
            }
            if(status=="external"||status=="outside")dst=raw;
            db.insert("INSERT INTO links VALUES(?,?,?,?)",{lower(e.name),dst,status,raw});
        }
        unordered_map<string,const Entry*> byName;
        for(const auto& e:entries)byName.emplace(lower(e.name),&e);
        for(auto& e:entries)if(e.type=="Shapefile"){
            auto key=lower(e.name);auto idx=key.substr(0,key.size()-3)+"shx";
            auto found=byName.find(idx);
            string status="missing";uint64_t records=0;
            if(found!=byName.end()){
                ifstream shx(root/from_utf(found->second->name),ios::binary),shp(root/from_utf(e.name),ios::binary);
                auto word=[](istream& s){
                    unsigned char b[4]{};
                    if(!s.read(reinterpret_cast<char*>(b),4))throw runtime_error("short index");
                    return (uint64_t(b[0])<<24)|(uint64_t(b[1])<<16)|(uint64_t(b[2])<<8)|b[3];
                };
                auto length=fs::file_size(root/from_utf(e.name));
                shx.seekg(100);uint64_t off=100;
                status=found->second->type=="SHX"?"ok":"invalid";
                while(status=="ok"&&off<length){
                    if(shx.peek()==EOF||word(shx)*2!=off){status="mismatch";break;}
                    if(length-off<12){status="truncated";break;}
                    shp.seekg(streamoff(off));
                    if(word(shp)!=records+1){status="sequence";break;}
                    auto bytes=word(shp)*2;
                    if(bytes<4||bytes>length-off-8){status="truncated";break;}
                    if(word(shx)*2!=bytes){status="mismatch";break;}
                    off+=bytes+8;++records;
                }
                if(status=="ok"&&shx.peek()!=EOF)status="mismatch";
            }
            db.insert("INSERT INTO shape_index VALUES(?,?,?)",{key,to_string(records),status});
        }
        db.exec("CREATE VIEW layer_alignment AS SELECT s.file,s.records,s.status AS index_status,"
                "d.value AS dbf_count, CASE WHEN s.status!='ok' THEN 'invalid_index' WHEN d.value IS NULL THEN 'missing_dbf' "
                "WHEN CAST(d.value AS INTEGER)!=s.records THEN 'count_mismatch' WHEN l.value='ok' THEN 'ok' ELSE 'invalid_layout' END AS status "
                "FROM shape_index s LEFT JOIN metadata d ON d.id=substr(s.file,1,length(s.file)-3)||'dbf' AND d.key='dbf_records' "
                "LEFT JOIN metadata l ON l.id=d.id AND l.key='dbf_layout';COMMIT");
    }catch(...){error_code ec;fs::remove(file,ec);throw;}
}
void inspect_project(const fs::path& path){
    DB db(path,true);
    db.exec("SELECT id,type FROM files ORDER BY id;SELECT object,algorithm,total,unit FROM runs;SELECT src,dst,status FROM links ORDER BY src,dst;",
        [](void*,int n,char** vals,char**){for(int i=0;i<n;i++)cout<<(i?"\t":"")<<(vals[i]?vals[i]:"");cout<<"\n";return 0;});
}
static double number(const string& text){
    double val{};
    auto end=text.data()+text.size();
    auto r=from_chars(text.data(),end,val);
    if(r.ec!=errc{}||r.ptr!=end||!isfinite(val))throw runtime_error("invalid number");
    return val;
}
static double flow_csv(const fs::path& path){
    ifstream in(path);
    string row;
    getline(in,row);
    if(row.starts_with("\xef\xbb\xbf"))row.erase(0,3);
    if(trim(row)!="seconds,instant_m3_s") throw runtime_error("expected seconds,instant_m3_s");
    Flow q;
    while(getline(in,row)){
        auto i=row.find(',');
        if(i==string::npos)throw runtime_error("expected two columns");
        double us=number(trim(row.substr(0,i)))*1e6;
        if(abs(us)>9e15||abs(us-round(us))>1e-6)throw runtime_error("time not representable in microseconds");
        q.offsets.emplace_back(llround(us));
        q.values.push_back(number(trim(row.substr(i+1))));
    }
    if(in.bad())throw runtime_error("read failed");
    Graph g;
    g.source("flow",move(q));g.add("V",{"flow"},flow_volume());
    return get<Volume>(*g.get("V")).cubic_metres;
}
void sections(const fs::path& path,double stage,const string& label,double slope,double flow){
    DB db(path,true);
    Unit unit=parse_unit(label);
    const double scale=convert(1,unit,Unit::m);
    sqlite3_stmt* systems=nullptr;
    if(sqlite3_prepare_v2(db.db,"SELECT DISTINCT value FROM metadata WHERE key='unit_system'",-1,&systems,nullptr))
        throw runtime_error(sqlite3_errmsg(db.db));
    unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> check(systems,sqlite3_finalize);
    int status;
    while((status=sqlite3_step(systems))==SQLITE_ROW){
        const auto* value=sqlite3_column_text(systems,0);
        if(!value)throw runtime_error("unknown unit system");
        string system(reinterpret_cast<const char*>(value));
        if((system=="english units"&&unit!=Unit::ft)||(system=="si units"&&unit!=Unit::m))
            throw runtime_error("section coordinate unit conflicts with project");
    }
    if(status!=SQLITE_DONE)throw runtime_error("cannot check units");
    sqlite3_stmt* raw=nullptr;
    if(sqlite3_prepare_v2(db.db,"SELECT file,byte_end,river,reach,station,distance,elevation FROM sections ORDER BY file,byte_end,point",-1,&raw,nullptr))
        throw runtime_error(sqlite3_errmsg(db.db));
    unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> st(raw,sqlite3_finalize);
    vector<Point> points;
    string key,file,offset;
    sqlite3_stmt* lookup=nullptr;
    if(slope&&sqlite3_prepare_v2(db.db,"SELECT distance,manning,flag,left_bank,right_bank FROM roughness JOIN banks USING(file,section_end) WHERE file=? AND section_end=? ORDER BY segment",-1,&lookup,nullptr))
        throw runtime_error(sqlite3_errmsg(db.db));
    unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> cleanup(lookup,sqlite3_finalize);
    auto hydraulic=[&](){
        sqlite3_reset(lookup);
        if(sqlite3_bind_text(lookup,1,file.c_str(),-1,SQLITE_TRANSIENT)||sqlite3_bind_text(lookup,2,offset.c_str(),-1,SQLITE_TRANSIENT))
            throw runtime_error("roughness key");
        vector<Roughness> ns;
        double left=0,right=0;
        int rc;
        while((rc=sqlite3_step(lookup))==SQLITE_ROW){
            for(int i=0;i<5;i++){
                auto type=sqlite3_column_type(lookup,i);
                if(type!=SQLITE_FLOAT&&type!=SQLITE_INTEGER)throw runtime_error("invalid hydraulic parameter");
            }
            if(sqlite3_column_double(lookup,2)!=0)throw runtime_error("unsupported roughness flag");
            ns.push_back({sqlite3_column_double(lookup,0)*scale,sqlite3_column_double(lookup,1)});
            left=sqlite3_column_double(lookup,3)*scale;right=sqlite3_column_double(lookup,4)*scale;
        }
        if(rc!=SQLITE_DONE)throw runtime_error("roughness lookup");
        for(auto& a:points){a.x*=scale;a.z*=scale;}
        Channel c(points,ns,left,right);
        auto emit=[&](const char* kind,const HydraulicState& s,double residual,int iterations){
            cout<<key<<'\t'<<kind<<'\t'<<s.stage<<'\t'<<s.stage-c.bed<<'\t'<<s.area<<'\t'<<s.perimeter<<'\t'<<s.width<<'\t'<<(s.perimeter?s.area/s.perimeter:0);
            for(auto k:s.zones)cout<<'\t'<<k;
            cout<<'\t'<<s.K<<'\t'<<s.K*sqrt(slope)<<'\t'<<critical_capacity(s)<<'\t'<<residual<<'\t'<<iterations<<'\n';
        };
        if(!flow)for(auto& s:c.table(int(stage)))emit("table",s,0,0);
        else for(bool critical:{false,true}){
            auto roots=c.solve(flow,slope,critical);
            string kind=critical?"critical":"normal";
            if(roots.empty())cout<<key<<'\t'<<kind<<"_no_root"<<string(14,'\t')<<'\n';
            for(auto r:roots)emit(kind.c_str(),c.at(r.stage),r.residual,r.iterations);
        }
    };
    auto text=[&](int i){auto p=sqlite3_column_text(raw,i);if(!p)throw runtime_error("null section");return string(reinterpret_cast<const char*>(p));};
    auto flush=[&](){
        if(points.empty())return;
        if(slope){hydraulic();points.clear();return;}
        auto w=wet_section(points,stage);
        cout<<key<<'\t'<<w.area*scale*scale<<'\t'<<w.perimeter*scale<<'\t'<<w.width*scale<<'\t'<<w.radius*scale<<'\t'<<w.open_left<<'\t'<<w.open_right<<'\n';
        points.clear();
    };
    if(slope)cout<<setprecision(17)<<"file\tbyte_end\triver\treach\tstation\tkind\tstage_m\tdepth_m\tarea_m2\tperimeter_m\twidth_m\tradius_m\tK_left\tK_channel\tK_right\tK\tQ_m3s\tQc_m3s\tresidual_m3s\titerations\n";
    else cout<<setprecision(17)<<"file\tbyte_end\triver\treach\tstation\tarea_m2\tperimeter_m\twidth_m\tradius_m\topen_left\topen_right\n";
    int rc;
    while((rc=sqlite3_step(raw))==SQLITE_ROW){
        auto k=text(0)+"\t"+text(1)+"\t"+text(2)+"\t"+text(3)+"\t"+text(4);
        if(k!=key){flush();key=move(k);file=text(0);offset=text(1);}
        for(int col:{5,6}){
            int type=sqlite3_column_type(raw,col);
            if(type!=SQLITE_FLOAT&&type!=SQLITE_INTEGER)throw runtime_error("invalid section coordinate");
        }
        points.push_back({sqlite3_column_double(raw,5),sqlite3_column_double(raw,6)});
    }
    if(rc!=SQLITE_DONE||points.empty())throw runtime_error("no readable cross sections");
    flush();
}
#include "steady_db.hpp"
#include "attributes.hpp"
void calculate(const fs::path& path){
    cout<<setprecision(17)<<flow_csv(path)<<" m3\n";
}
}