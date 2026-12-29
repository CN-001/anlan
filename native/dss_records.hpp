#pragma once
// DSS7 worker-private typed records. HEC owns no caller buffers.
namespace records {
struct Paired {
    vector<double> x,y; // curve-major
    int curves{};
    string xu,xt,yu,yt,zone,labels;
    bool operator==(const Paired&)const=default;
};
inline Paired paired(dss_file* f,const string& p){
    int n=0,m=0,l=0;
    char xu[129]{},xt[129]{},yu[129]{},yt[129]{},z[129]{};
    int rc=hec_dss_pdRetrieveInfo(f,p.c_str(),&n,&m,xu,128,yu,128,xt,128,yt,128,&l);
    require(!rc&&n>0&&m>0&&int64_t(n)*m<=5000000&&l>=0&&l<10000000,"paired sizes");
    Paired r;
    r.x.resize(n);r.y.resize(size_t(n)*m);r.curves=m;
    vector<char> names(l+1);
    int a=0,b=0;
    rc=hec_dss_pdRetrieve(f,p.c_str(),r.x.data(),n,r.y.data(),n*m,&a,&b,xu,128,xt,128,yu,128,yt,128,names.data(),l,z,128);
    require(!rc&&a==n&&b==m,"paired retrieve");
    r.xu=xu;r.xt=xt;r.yu=yu;r.yt=yt;r.zone=z;r.labels.assign(names.data(),l);
    while(!r.labels.empty()&&r.labels.back()==0)r.labels.pop_back();
    return r;
}
inline void store(dss_file* f,const string& p,Paired& r){
    int n=int(r.x.size()),m=r.curves;
    require(!hec_dss_pdStore(f,p.c_str(),r.x.data(),n,r.y.data(),n*m,n,m,r.xu.c_str(),r.xt.c_str(),r.yu.c_str(),r.yt.c_str(),r.labels.c_str(),int(r.labels.size()),r.zone.c_str()),"paired store");
}
struct Events {
    vector<int64_t> secondsSinceStart;
    vector<double> values;
    vector<int> flags;
    string packedNotes;
    string unit,type,zone;
    bool operator==(const Events&)const=default;
};
inline Events events(dss_file* f,const string& p,const Stamp& a,const Stamp& b){
    int n=0,w=0;
    require(b.t>a.t&&p.find("/IR-")!=string::npos,"expected irregular pathname and increasing dates");
    auto first=a.date.c_str(),endDate=b.date.c_str(),start=a.time.c_str(),end=b.time.c_str();
    int rc=hec_dss_tsGetSizes(f,p.c_str(),first,start,endDate,end,&n,&w);
    require(!rc&&n>0&&n<=100000&&w>=0&&w<=1,"irregular sizes "+to_string(rc)+" count "+to_string(n));
    vector<int> t(n),quality(size_t(n)*w+1);
    vector<double> values(n);
    // Sizes may describe the entire time window, not the number of events.
    // Keep the original memory ceiling and reject possibly clipped notes.
    const int width=(std::min)(4098,(25000*4097)/n);
    vector<char> notes(size_t(n)*width);
    char u[129]{},k[129]{},z[129]{};
    int got=0,base=0,gran=0;
    rc=hec_dss_tsRetrieve(f,p.c_str(),first,start,endDate,end,t.data(),values.data(),n,notes.data(),width,&got,quality.data(),w,&base,&gran,u,128,k,128,z,128);
    require(!rc&&got>0&&got<=n&&gran>0,"irregular retrieve");
    Events r;
    r.unit=u;r.type=k;r.zone=z;
    for(int i=0;i<got;i++){
        auto stamp=sys_days(year(1899)/12/31)+days(base)+seconds(int64_t(t[i])*gran);
        if(stamp<a.t||stamp>b.t)continue;
        auto offset=(stamp-a.t).count();
        require(r.secondsSinceStart.empty()||offset>r.secondsSinceStart.back(),"event order");
        if(w)r.flags.push_back(quality[i]);
        auto note=notes.data()+size_t(i)*width;
        auto length=strnlen(note,width);
        require(length+1<static_cast<size_t>(width),"irregular note may be truncated; shorten window");
        r.packedNotes.append(note,length+1);
        r.secondsSinceStart.push_back(offset);r.values.push_back(values[i]);
    }
    require(!r.values.empty(),"no events");
    return r;
}
inline void store(dss_file* f,const string& p,const Stamp& a,Events& r){
    vector<int> ticks;
    auto initial=(a.t-floor<days>(a.t)).count();
    int gran=all_of(r.secondsSinceStart.begin(),r.secondsSinceStart.end(),[](auto t){return t%60==0;})?60:1;
    for(auto t:r.secondsSinceStart){
        require((t+initial)/gran<=INT_MAX,"window too large");
        ticks.push_back(int((t+initial)/gran));
    }
    require(!hec_dss_tsStoreIrregular(f,p.c_str(),a.date.c_str(),ticks.data(),gran,r.values.data(),int(ticks.size()),
        r.flags.empty()?nullptr:r.flags.data(),int(r.flags.size()),
        r.packedNotes.size()==ticks.size()?nullptr:r.packedNotes.data(),
        r.packedNotes.size()==ticks.size()?0:int(r.packedNotes.size()),0,r.unit.c_str(),r.type.c_str(),r.zone.c_str(),0),"irregular store");
}
inline void executeRecord(int argc,wchar_t** argv,const fs::path& db,bool pd){
    const int required=pd?4:6;
    require(argc==required||argc==required+1,"paired file path [new.dss] | events file path start end [new.dss]");
    const bool save=argc>required;
    if(save)require(!fs::exists(argv[required]),"output exists");
    auto p=ascii(argv[3]);
    require(!p.empty()&&p.size()<390&&p.front()=='/'&&p.back()=='/'&&count(p.begin(),p.end(),'/')==7,"invalid pathname");
    fs::copy_file(argv[2],db);
    File input(db,false);
    auto output=db.parent_path()/"output.dss";
    cout<<setprecision(17);
    if(pd){
        auto r=paired(input.handle,p);
        if(save){
            File target(output,true);store(target.handle,p,r);target.close();
            File check(output,false);require(paired(check.handle,p)==r,"paired roundtrip");check.close();
        }
        cout<<"paired\t"<<r.x.size()<<"\t"<<r.curves<<"\t"<<r.xu<<"\t"<<r.yu<<"\n";
        for(size_t i=0;i<r.x.size();i++){
            cout<<r.x[i];
            for(int j=0;j<r.curves;j++)cout<<'\t'<<r.y[r.x.size()*j+i];
            cout<<'\n';
        }
    }else{
        auto a=parse(ascii(argv[4])),b=parse(ascii(argv[5]));
        auto r=events(input.handle,p,a,b);
        if(save){
            File target(output,true);store(target.handle,p,a,r);target.close();
            File check(output,false);require(events(check.handle,p,a,b)==r,"events roundtrip");check.close();
        }
        cout<<"events\t"<<r.unit<<"\t"<<r.type<<"\t"<<r.zone<<"\n";
        for(size_t i=0;i<r.values.size();i++){
            cout<<r.secondsSinceStart[i]<<"\t";
            if(r.values[i]==-double(FLT_MAX))cout<<"NA";else cout<<r.values[i];
            cout<<"\n";
        }
    }
    if(save)fs::copy_file(output,argv[required]);
}
}