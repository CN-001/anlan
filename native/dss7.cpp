// Standalone process: HEC library global state and file handles stay out of the solver.
#include "core.hpp"
#include <windows.h>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <iomanip>
#include <vector>
#include <chrono>
#include <algorithm>
#include <cmath>
#include <cfloat>
#include <map>
#include <charconv>
extern "C" {
#include "hecdss.h"
}
using namespace std;
namespace fs=std::filesystem;
using namespace chrono;
static void require(bool b,const string& why){if(!b)throw runtime_error(why);}
struct Scratch{
    fs::path dir;
    Scratch(){
        dir=fs::temp_directory_path()/(L"hydro7-"+to_wstring(GetCurrentProcessId())+L"-"+to_wstring(GetTickCount64()));
        require(fs::create_directory(dir),"scratch");
    }
    ~Scratch(){error_code ec;fs::remove_all(dir,ec);}
};
struct File{
    dss_file* handle=nullptr;
    File(const fs::path& p,bool create){
        auto name=p.string();
        if(!create)require(hec_dss_getFileVersion(name.c_str())==7,"DSS7 required; use DSS6 bridge for version 6");
        int rc=hec_dss_open(name.c_str(),&handle);
        require(rc==0&&handle,"open "+to_string(rc));
    }
    File(const File&)=delete;
    ~File(){if(handle)hec_dss_close(handle);}
    void close(){int rc=hec_dss_close(handle);handle=nullptr;require(rc==0,"close");}
};
static string ascii(wstring w){
    for(auto c:w) require(c>=32&&c<127,"expected ASCII metadata");
    string r;for(auto c:w)r+=static_cast<char>(c);return r;
}
static int interval(const string& path){
    require(path.size()>6&&path.size()<390&&path.front()=='/'&&path.back()=='/'&&count(path.begin(),path.end(),'/')==7,"six-part DSS pathname required");
    stringstream ss(path.substr(1)); string part;
    for(int i=0;i<5;i++){
        getline(ss,part,'/');
        if(i==3)require(part.empty(),"use blank D and explicit window");
    }
    for(auto& c:part)c=char(toupper(c));
    static const map<string,int> steps={{"1MIN",60},{"5MIN",300},{"10MIN",600},{"15MIN",900},{"30MIN",1800},{"1HOUR",3600},{"6HOUR",21600},{"1DAY",86400}};
    require(steps.contains(part),"unsupported interval");
    return steps.at(part);
}
struct Stamp{
    sys_seconds t;
    string date,time;
    explicit Stamp(sys_seconds x):t(x){
        auto d=floor<days>(x);
        year_month_day ymd(d);
        hh_mm_ss tod(x-d);
        static const char* months[]={"JAN","FEB","MAR","APR","MAY","JUN","JUL","AUG","SEP","OCT","NOV","DEC"};
        char buf[32];
        snprintf(buf,sizeof(buf),"%02u%s%04d",unsigned(ymd.day()),months[unsigned(ymd.month())-1],int(ymd.year()));date=buf;
        snprintf(buf,sizeof(buf),"%02d:%02d",int(tod.hours().count()),int(tod.minutes().count()));time=buf;
    }
};
static Stamp parse(const string& s){
    int y=0,m=0,d=0,h=0,n=0;
    require(s.size()==16&&s[4]=='-'&&s[7]=='-'&&s[10]=='T'&&s[13]==':'&&count_if(s.begin(),s.end(),[](char c){return c>='0'&&c<='9';})==12,"date syntax");
    require(s.size()==16&&sscanf_s(s.c_str(),"%4d-%2d-%2dT%2d:%2d",&y,&m,&d,&h,&n)==5,"expected YYYY-MM-DDTHH:MM");
    year_month_day a{year(y),month(unsigned(m)),day(unsigned(d))};
    require(y>=1800&&y<=2200&&a.ok()&&h>=0&&h<24&&n>=0&&n<60,"invalid date");
    return Stamp(sys_days(a)+hours(h)+minutes(n));
}
static void catalog(dss_file* f){
    int count=hec_dss_record_count(f),width=hec_dss_CONSTANT_MAX_PATH_SIZE();
    require(count>=0&&width>0&&int64_t(count)*width<256000000,"catalog limit");
    if(!count)return;
    vector<char> buf(size_t(count)*width);
    vector<int> types(count);
    int n=hec_dss_catalog(f,buf.data(),types.data(),"",count,width);
    require(n>=0&&n<=count,"catalog failed");
    for(int i=0;i<n;i++){
        auto p=buf.data()+size_t(i)*width;
        cout<<types[i]<<"\t"<<string(p,strnlen(p,width))<<"\n";
    }
}
struct Series{
    string units,type,zone;
    vector<double> values;
    vector<int> flags;
    string packed;
    bool operator==(const Series&)const=default;
};
static Series read7(dss_file* f,const string& p,Stamp a,Stamp b){
    int dt=interval(p);
    auto len=(b.t-a.t).count();
    require(len>=0&&len%dt==0&&len/dt<100000,"invalid window or >100000 points");
    int n=int(len/dt)+1,avail=0,w=0;
    int rc=hec_dss_tsGetSizes(f,p.c_str(),a.date.c_str(),a.time.c_str(),b.date.c_str(),b.time.c_str(),&avail,&w);
    require(rc==0&&w>=0&&w<64,"record sizes "+to_string(rc));
    vector<int> times(n),quality(size_t(n)*w+1);
    vector<double> vals(n);
    const int width=(std::min)(4098,(25000*4097)/n);
    vector<char> notes(size_t(n)*width);
    char u[129]{},k[129]{},z[129]{};
    int got=0,base=0,gran=0;
    rc=hec_dss_tsRetrieve(f,p.c_str(),a.date.c_str(),a.time.c_str(),b.date.c_str(),b.time.c_str(),times.data(),vals.data(),n,notes.data(),width,&got,quality.data(),w,&base,&gran,u,128,k,128,z,128);
    require(rc==0&&got==n&&*u&&*k,"retrieve status "+to_string(rc)+" count "+to_string(got));
    for(int i=0;i<got;i++){
        auto timestamp=sys_days(year(1899)/12/31)+days(base)+seconds(int64_t(times[i])*gran);
        require(timestamp==a.t+seconds(int64_t(i)*dt),"time axis mismatch");
    }
    string packed;
    for(int i=0;i<got;i++){
        auto note=notes.data()+size_t(i)*width;
        auto size=strnlen(note,width);
        require(size+1<static_cast<size_t>(width),"regular note may be truncated");
        packed.append(note,size+1);
    }
    if(packed.size()==size_t(got))packed.clear();
    quality.resize(size_t(got)*w);
    return {u,k,z,move(vals),move(quality),move(packed)};
}
#include <array>
#include "dss_records.hpp"
#include "dss_grid.hpp"
#include "dss_batch.hpp"
static hydro::TimeSeries samples(dss_file* db,const string& p,Stamp a,Stamp b){
    hydro::TimeSeries s;
    s.local_origin=chrono::local_time<hydro::Tick>(a.t.time_since_epoch());
    if(p.find("/IR-")!=string::npos){
        auto r=records::events(db,p,a,b);
        s.unit=hydro::parse_unit(r.unit);s.kind=hydro::parse_kind(r.type);
        s.zone=r.zone;s.values=move(r.values);s.quality=move(r.flags);s.notes=move(r.packedNotes);
        for(auto t:r.secondsSinceStart)s.offsets.emplace_back(seconds(t));
    }else{
        auto r=read7(db,p,a,b);
        s.unit=hydro::parse_unit(r.units);s.kind=hydro::parse_kind(r.type);
        s.zone=r.zone;s.values=move(r.values);s.quality=move(r.flags);s.notes=move(r.packed);
        s.step=seconds(interval(p));
    }
    for(double x:s.values)s.missing.push_back(x==-double(FLT_MAX));
    return s;
}
static void execute(int argc,wchar_t** argv){
    require(argc>=3,"catalog | read | series file path start end unit | batch list.tsv new.dss | volume | write | paired file path [new.dss] | events file path start end [new.dss] | grid file path [new.dss]");
    auto cmd=ascii(argv[1]);fs::path file=argv[2];
    Scratch temp;auto db=temp.dir/"series.dss";
    hec_dss_set_value("mlvl",0);
    if(cmd=="batch"){require(argc==4,"batch list.tsv new.dss");return batch::run(file,argv[3],temp.dir);}
    if(cmd=="grid")return records::gridCommand(argc,argv,db);
    if(cmd=="paired"||cmd=="events")return records::executeRecord(argc,argv,db,cmd=="paired");
    if(cmd=="write"||cmd=="write-meta"){
        require(argc==9&&!fs::exists(file),"new output and 7 arguments required");
        auto path=ascii(argv[3]);int dt=interval(path);auto a=parse(ascii(argv[4]));
        string units=ascii(argv[5]),type=ascii(argv[6]),zone=ascii(argv[7]);
        require(!units.empty()&&units.size()<25&&type.size()<25&&zone.size()<48,"metadata length");
        ifstream in{fs::path(argv[8])};vector<double> v;string line;
        vector<int> flags;string packed;
        while(getline(in,line)){
            if(cmd=="write-meta"){
                auto a1=line.find('\t'),b1=line.find('\t',a1+1);
                require(a1!=string::npos&&b1!=string::npos,"expected value, quality and note");
                int flag=0;
                auto q=from_chars(line.data()+a1+1,line.data()+b1,flag);
                require(q.ec==errc{}&&q.ptr==line.data()+b1,"bad quality");
                auto note=line.substr(b1+1);
                require(note.size()<=120&&note.find('\0')==string::npos,"bad note");
                flags.push_back(flag);packed+=note;packed.push_back('\0');line.resize(a1);
            }
            double x=0;
            auto r=from_chars(line.data(),line.data()+line.size(),x);
            require(r.ec==errc{}&&r.ptr==line.data()+line.size()&&isfinite(x)&&x>-1e30&&v.size()<100000,"invalid value");
            v.push_back(x);
        }
        require(in.eof()&&!v.empty(),"empty input");
        if(packed.size()==flags.size())packed.clear();
        File dest(db,true);
        int rc=hec_dss_tsStoreRegular(dest.handle,path.c_str(),a.date.c_str(),a.time.c_str(),v.data(),int(v.size()),flags.empty()?nullptr:flags.data(),int(flags.size()),packed.empty()?nullptr:packed.data(),int(packed.size()),0,units.c_str(),type.c_str(),zone.c_str(),0);
        require(rc==0,"store status "+to_string(rc));dest.close();
        File check(db,false);
        auto out=read7(check.handle,path,a,Stamp(a.t+seconds(dt*int64_t(v.size()-1))));
        require(out.values==v&&out.type==type&&out.units==units&&out.zone==zone,"write verification mismatch");
        if(cmd=="write-meta")require(out.flags==flags&&out.packed==packed,"quality or notes lost");
        check.close();
        fs::copy_file(db,file);
        cout<<"verified "<<v.size()<<"\n";
    }else{
        require(fs::is_regular_file(file),"missing source");
        fs::copy_file(file,db);
        File src(db,false);
        if(cmd=="catalog"&&argc==3)catalog(src.handle);
        else{
            require(((cmd=="read"||cmd=="volume")&&argc==6)||(cmd=="series"&&argc==7)||(cmd=="resample"&&argc==8),"expected read/volume file path start end | series file path start end unit");
            auto p=ascii(argv[3]);auto a=parse(ascii(argv[4]));
            auto b=parse(ascii(argv[5]));
            if(cmd=="series"||cmd=="volume"||cmd=="resample"){
                auto q=samples(src.handle,p,a,b);
                if(cmd=="volume"){
                    require(q.offsets.empty(),"irregular events need explicit interpolation policy");
                    cout<<setprecision(17)<<hydro::integrate(q).cubic_metres<<" m3\n";
                }else{
                    q.to(hydro::parse_unit(ascii(argv[6])));
                    hydro::Tick base{};
                    if(cmd=="resample"){
                        string input=ascii(argv[7]);int secondsStep=0;
                        auto result=from_chars(input.data(),input.data()+input.size(),secondsStep);
                        require(result.ec==errc{}&&result.ptr==input.data()+input.size()&&secondsStep>0,"target seconds");
                        auto start=*q.local_origin;
                        q=hydro::resample(q,seconds(secondsStep));
                        base=*q.local_origin-start;
                        const char* names[]={"INST-VAL","MEAN-START","PER-AVER","PER-CUM","INST-CUM"};
                        cout<<"kind\t"<<names[int(q.kind)]<<"\tstep_s\t"<<secondsStep<<"\n";
                    }
                    cout<<setprecision(17)<<"unit\t"<<hydro::measure(q.unit).symbol<<"\tzone\t"<<q.zone<<'\n';
                    for(size_t i=0;i<q.values.size();++i){
                        auto t=q.offsets.empty()?q.step*int64_t(i):q.offsets[i];
                        cout<<(t+base).count()<<'\t';
                        if(q.missing[i])cout<<"NA";else cout<<q.values[i];
                        cout<<'\n';
                    }
                }
                src.close();return;
            }
            auto out=read7(src.handle,p,a,b);
            cout<<"meta\t"<<out.units<<"\t"<<out.type<<"\t"<<out.zone<<"\n"<<setprecision(17);
            const int step=interval(p);int64_t i=0;
            for(double x:out.values){
                cout<<i++*step<<"\t";
                if(x==-double(FLT_MAX))cout<<"NA";else cout<<x;
                cout<<"\n";
            }
        }
        src.close();
    }
}
int wmain(int argc,wchar_t** argv){
    try{execute(argc,argv);}
    catch(const exception& e){cerr<<e.what()<<"\n";return 1;}
}