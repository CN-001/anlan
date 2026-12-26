#pragma once
// Typed, file-scoped readers. Preserve original numeric spellings until SQLite binding.
namespace exchange {
inline int countOf(const string& s){
    int n=0;
    auto end=s.data()+s.size();
    auto r=from_chars(s.data(),end,n);
    if(r.ec!=errc{}||r.ptr!=end||n<1||n>1000000)throw runtime_error("invalid RAS count");
    return n;
}
inline vector<string> parts(const string& s){
    vector<string> v;istringstream is(s);string f;
    while(getline(is,f,','))v.push_back(trim(f));
    return v;
}
inline vector<string> fixed8(istream& in,int required){
    vector<string> values;string line;
    while(int(values.size())<required){
        if(!getline(in,line))throw runtime_error("truncated RAS values");
        if(line.ends_with('\r'))line.pop_back();
        if(line.empty())throw runtime_error("empty RAS row");
        for(size_t i=0;i<line.size();i+=8){
            auto s=trim(line.substr(i,8));
            if(s.empty()&&trim(line.substr(i)).empty())break;
            double x{};
            auto r=from_chars(s.data(),s.data()+s.size(),x);
            if(r.ec!=errc{}||r.ptr!=s.data()+s.size()||!isfinite(x)||int(values.size())>=required)
                throw runtime_error("invalid RAS fixed-width value");
            values.push_back(s);
        }
    }
    return values;
}
inline void schema(DB& db){
    db.exec("CREATE TABLE roughness(file REFERENCES files(id),section_end INTEGER,segment INTEGER,distance REAL,manning REAL,flag REAL,PRIMARY KEY(file,section_end,segment));"
        "CREATE TABLE banks(file REFERENCES files(id),section_end INTEGER,left_bank REAL,right_bank REAL,PRIMARY KEY(file,section_end));"
        "CREATE TABLE windows(file REFERENCES files(id),gauge_end INTEGER,variant TEXT,starts TEXT,ends TEXT,PRIMARY KEY(file,gauge_end));"
        "CREATE TABLE shape_index(file REFERENCES files(id),records INTEGER,status TEXT,PRIMARY KEY(file));"
        "CREATE TABLE sections(file REFERENCES files(id),byte_end INTEGER,river TEXT,reach TEXT,station TEXT,point INTEGER,distance REAL,elevation REAL,PRIMARY KEY(file,byte_end,point));"
        "CREATE TABLE flows(file REFERENCES files(id),byte_end INTEGER,river TEXT,reach TEXT,station TEXT,profile TEXT,discharge REAL,PRIMARY KEY(file,byte_end,profile));"
        "CREATE TABLE gauges(file REFERENCES files(id),byte_end INTEGER,gauge TEXT,dss TEXT,pathname TEXT,units TEXT,kind TEXT,PRIMARY KEY(file,byte_end));"
        "CREATE VIEW layer_counts AS SELECT m.id,m.value AS shapes,d.value AS attributes,x.value AS offsets "
        "FROM metadata m LEFT JOIN metadata d ON d.id=substr(m.id,1,length(m.id)-3)||'dbf' AND d.key='dbf_records' "
        "LEFT JOIN metadata x ON x.id=substr(m.id,1,length(m.id)-3)||'shx' AND x.key='index_records' WHERE m.key='shape_records';"
        "CREATE VIEW resolved_links AS SELECT l.*,f.name AS actual_name FROM links l LEFT JOIN files f ON l.status='ok' AND f.id=l.dst;");
}
inline optional<chrono::local_seconds> hmsTime(const string& s){
    using namespace chrono;
    istringstream in(s);int d,y,h,m;string mon;char comma,colon;
    if(!(in>>d>>mon>>y>>comma>>h>>colon>>m)||comma!=','||colon!=':'||y<1||y>9999||d<1||d>31||h<0||h>24||m<0||m>59||(h==24&&m))return {};
    in>>ws;if(!in.eof())return {};
    static const array<string,12> months={"january","february","march","april","may","june","july","august","september","october","november","december"};
    mon=lower(mon);
    for(unsigned i=0;i<12;i++)if(months[i]==mon||months[i].substr(0,3)==mon){
        year_month_day date{year(y),month(i+1),day(unsigned(d))};
        if(date.ok())return local_days(date)+hours(h)+minutes(m);
    }
    return {};
}
inline void extract(DB& db,const string& id,const fs::path& path,const string& type,Entry& entry){
    if(type!="RAS-geometry"&&type!="RAS-flow"&&!id.ends_with(".gage"))return;
    ifstream in(path,ios::binary);
    if(!in)throw runtime_error("source inaccessible");
    string line,river,reach,station,gauge,dss,unit,kind;
    string sectionEnd,variant,gaugeEnd,start,finish,pathname;
    auto flush=[&](){
        if(!gaugeEnd.empty()){
            db.insert("INSERT INTO windows VALUES(?,?,?,?,?)",{id,gaugeEnd,variant,start,finish});
            string key="gage."+gaugeEnd+".";
            auto a=hmsTime(start),b=hmsTime(finish);
            auto& fields=entry.metadata;
            db.insert("INSERT INTO gauges VALUES(?,?,?,?,?,?,?)",{id,gaugeEnd,gauge,dss,pathname,unit,kind});
            if(pathname.starts_with("/")&&pathname.ends_with("/")&&count(pathname.begin(),pathname.end(),'/')==7){
                array<string,6> parts;
                istringstream stream(pathname.substr(1));
                for(auto& part:parts)getline(stream,part,'/');
                fields.emplace_back(key+"query_path","/"+parts[0]+"/"+parts[1]+"/"+parts[2]+"//"+parts[4]+"/"+parts[5]+"/");
                const map<string,int> intervals={{"1min",60},{"5min",300},{"10min",600},{"15min",900},{"30min",1800},{"1hour",3600},{"6hour",21600},{"1day",86400}};
                auto found=intervals.find(lower(parts[4]));
                if(found!=intervals.end()){
                    int dt=found->second;
                    fields.emplace_back(key+"step_seconds",to_string(dt));
                    if(a&&b&&*b>=*a){
                        auto duration=(*b-*a).count();
                        if(duration%dt==0)fields.emplace_back(key+"expected_points",to_string(duration/dt+1));
                        else fields.emplace_back(key+"alignment","partial");
                    }
                }
            }
            if(a&&b&&*b>=*a){
                fields.emplace_back(key+"start_local_seconds",to_string(a->time_since_epoch().count()));
                fields.emplace_back(key+"duration_seconds",to_string((*b-*a).count()));
            }else fields.emplace_back(key+"window_status","unresolved");
            try{fields.emplace_back(key+"unit",measure(parse_unit(unit)).symbol);}
            catch(const invalid_argument&){fields.emplace_back(key+"unit","unresolved");}
        }
        gaugeEnd.clear();start.clear();finish.clear();
    };
    vector<string> profiles;
    int n=0;bool section=false;
    while(getline(in,line)){
        if(line.starts_with("\xef\xbb\xbf"))line.erase(0,3);
        auto i=line.find(id.ends_with(".gage")?':':'=');
        if(i==string::npos)continue;
        auto k=lower(trim(line.substr(0,i))),v=trim(decode(line.substr(i+1)));
        auto pos=to_string(in.tellg()==streampos(-1)?fs::file_size(path):uintmax_t(in.tellg()));
        if(type=="RAS-geometry"||type=="RAS-flow"){
            static const set<string> networkKeys={"junct name","up river,reach","dn river,reach","junc l&a","river reach","type rm length l ch r","#sta/elev","exp/cntr","profile names","boundary for river rch & prof#","dn type","dn slope","dn known ws","up type"};
            if(networkKeys.contains(k))entry.metadata.emplace_back("ras."+k,k=="#sta/elev"?pos:v);
        }
        if(id.ends_with(".gage")){
            if(k=="gage"||k=="variant"||k=="end variant"){flush();variant=k=="variant"?v:"";}
            if(k=="start time")start=v;
            if(k=="end time")finish=v;
            if(k=="gage"){gauge=v;dss.clear();unit.clear();kind.clear();}
            if(k=="units")unit=v;
            if(k=="data type")kind=v;
            string flat;
            for(char c:k)if(c!=' '&&c!='\t')flat+=c;
            if(flat=="dssfilename"||flat=="dssfile")dss=v;
            if(flat=="dsspathname"){if(!gaugeEnd.empty())flush();gaugeEnd=pos;pathname=v;}
        }else if(type=="RAS-geometry"){
            if(k=="river reach"||k=="type rm length l ch r")sectionEnd.clear();
            if(k=="river reach"){
                auto a=parts(v);river=a.at(0);reach=a.at(1);section=false;
            }else if(k=="type rm length l ch r"){
                auto a=parts(v);section=a.at(0)=="1";station=a.at(1);
            }else if(k=="#sta/elev"&&section){
                if(river.empty()||reach.empty()||station.empty()) throw runtime_error("missing RAS section identity");
                auto count=countOf(v);auto xy=fixed8(in,count*2);
                for(int j=0;j<count;j++)db.insert("INSERT INTO sections VALUES(?,?,?,?,?,?,?,?)",
                    {id,pos,river,reach,station,to_string(j),xy[j*2],xy[j*2+1]});
                sectionEnd=pos;section=false;
            }else if(!sectionEnd.empty()&&k=="#mann"){
                int count=countOf(parts(v).at(0));
                auto values=fixed8(in,count*3);
                for(int j=0;j<count;j++)db.insert("INSERT INTO roughness VALUES(?,?,?,?,?,?)",
                    {id,sectionEnd,to_string(j),values[3*j],values[3*j+1],values[3*j+2]});
            }else if(!sectionEnd.empty()&&k=="bank sta"){
                auto banks=parts(v);
                db.insert("INSERT INTO banks VALUES(?,?,?,?)",{id,sectionEnd,banks.at(0),banks.at(1)});
            }
        }else if(k=="number of profiles")n=countOf(v);
        else if(k=="profile names")profiles=parts(v);
        else if(k=="river rch & rm"){
            if(!n||int(profiles.size())!=n)throw runtime_error("RAS profile count mismatch");
            auto a=parts(v),q=fixed8(in,n);
            for(int j=0;j<n;j++)db.insert("INSERT INTO flows VALUES(?,?,?,?,?,?,?)",
                {id,pos,a.at(0),a.at(1),a.at(2),profiles[j],q[j]});
        }
    }
    flush();
    if(in.bad())throw runtime_error("failed reading model");
}
}