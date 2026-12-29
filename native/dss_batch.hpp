#pragma once
// Process one selected record at a time. Re-read the immutable snapshots for verification.
namespace batch {
struct Row { string kind,path,start,end; fs::path snapshot; };
inline void transfer(const Row& r, dss_file* source,dss_file* target,bool verify){
    using namespace records;
    const auto& p=r.path;
    if(r.kind=="grid"){
        auto x=grid(source,p);
        if(verify)require(grid(target,p)==x,"grid mismatch");
        else storeGrid(target,p,x);
    }else if(r.kind=="paired"){
        auto x=paired(source,p);
        if(verify)require(paired(target,p)==x,"paired mismatch");
        else store(target,p,x);
    }else{
        auto a=parse(r.start),b=parse(r.end);
        if(r.kind=="events"){
            auto x=events(source,p,a,b);
            if(verify)require(events(target,p,a,b)==x,"event mismatch");
            else store(target,p,a,x);
        }else{
            auto x=read7(source,p,a,b);
            require(x.flags.size()<=x.values.size(),"multiword regular quality unsupported");
            if(verify){
                auto y=read7(target,p,a,b);
                require(x==y,"regular mismatch");
            }else require(!hec_dss_tsStoreRegular(target,p.c_str(),a.date.c_str(),a.time.c_str(),
                x.values.data(),int(x.values.size()),x.flags.empty()?nullptr:x.flags.data(),int(x.flags.size()),
                x.packed.empty()?nullptr:x.packed.data(),int(x.packed.size()),0,x.units.c_str(),x.type.c_str(),x.zone.c_str(),0),"regular store");
        }
    }
}
inline void run(const fs::path& list,const fs::path& output,const fs::path& dir){
    require(!fs::exists(output)&&fs::file_size(list)<=1048576,"output exists or list too large");
    ifstream in(list);string line;
    vector<Row> rows;map<fs::path,fs::path> copies;map<string,bool> keys;
    while(getline(in,line)){
        if(line.starts_with("\xef\xbb\xbf"))line.erase(0,3);
        istringstream stream(line);vector<string> f;string v;
        while(getline(stream,v,'\t'))f.push_back(v);
        require(rows.size()<512&&f.size()>=3&&!f[1].empty()&&!line.ends_with("\t"),"batch row");
        auto k=f[0],p=f[2];
        require(((k=="paired"||k=="grid")&&f.size()==3)||((k=="events"||k=="regular")&&f.size()==5),"batch fields");
        require(p.size()>6&&p.size()<390&&p.front()=='/'&&p.back()=='/'&&count(p.begin(),p.end(),'/')==7,"pathname");
        string key=p;
        for(auto& c:key){require(c>=32&&c<127,"ASCII pathname");if(c>='a'&&c<='z')c-=32;}
        require(keys.emplace(key,true).second,"duplicate pathname");
        auto src=fs::canonical(list.parent_path()/fs::path(u8string(f[1].begin(),f[1].end())));
        auto& copy=copies[src];
        if(copy.empty()){
            copy=dir/(to_string(copies.size())+".dss");
            fs::copy_file(src,copy);
        }
        f.resize(5);rows.push_back({k,p,f[3],f[4],copy});
    }
    require(in.eof()&&!rows.empty(),"empty or unreadable list");
    auto temp=dir/"result.dss";
    for(bool verify:{false,true}){
        File dest(temp,!verify);
        for(auto& r:rows){
            File input(r.snapshot,false);
            transfer(r,input.handle,dest.handle,verify);
            input.close();
        }
        dest.close();
    }
    auto stage=output;
    stage+=L".stage-"+to_wstring(GetCurrentProcessId());
    require(fs::create_directory(stage),"cannot stage");
    try{
        auto local=stage/"verified.dss";
        fs::copy_file(temp,local);
        require(MoveFileW(local.c_str(),output.c_str())!=0,"publish failed");
    }catch(...){error_code ec;fs::remove_all(stage,ec);throw;}
    error_code ec;fs::remove(stage,ec);
    cout<<"verified\t"<<rows.size()<<'\n';
}
}
