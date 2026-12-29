#pragma once
// Included by project.cpp inside hydro; only this adapter knows the v4 layout.
static void query(DB& db,const char* sql,auto visit){
    sqlite3_stmt* stmt=nullptr;
    if(sqlite3_prepare_v2(db.db,sql,-1,&stmt,nullptr))throw runtime_error(sqlite3_errmsg(db.db));
    unique_ptr<sqlite3_stmt,decltype(&sqlite3_finalize)> guard(stmt,sqlite3_finalize);
    int status;
    while((status=sqlite3_step(stmt))==SQLITE_ROW){
        auto field=[&](int i){
            auto p=sqlite3_column_text(stmt,i);
            if(!p)throw runtime_error("missing database field");
            return string(reinterpret_cast<const char*>(p));
        };
        visit(field);
    }
    if(status!=SQLITE_DONE)throw runtime_error(sqlite3_errmsg(db.db));
}
void steady_project(const fs::path& path,const string& mode,double value,const string& branch){
    DB db(path,true);
    auto need=[](bool ok,const char* message){if(!ok)throw runtime_error(message);};
    map<string,int> files;
    query(db,"SELECT type FROM files",[&](auto f){++files[f(0)];});
    need(files["HEC-RAS"]==1&&files["RAS-geometry"]==1&&files["RAS-flow"]==1&&files["RAS-plan"]==1,"select a single RAS project, geometry, plan and flow");
    set<string> refs;
    query(db,"SELECT d.type,l.status FROM links l JOIN files s ON l.src=s.id LEFT JOIN files d ON d.id=l.dst WHERE s.type='RAS-plan'",[&](auto f){
        need(f(1)=="ok","unresolved plan link");refs.insert(f(0));
    });
    need(refs.contains("RAS-geometry")&&refs.contains("RAS-flow"),"plan does not bind selected files");
    double scale=0,qscale=0;bool subcritical=false;
    query(db,"SELECT key,value FROM metadata WHERE key IN ('unit_system','flow_regime','friction slope method')",[&](auto f){
        if(f(0)=="friction slope method"){need(f(1)=="1","unsupported friction slope method");return;}
        if(f(0)=="flow_regime"){subcritical=f(1)=="subcritical flow";return;}
        need(!scale,"conflicting project units");
        bool english=f(1)=="english units";
        need(english||f(1)=="si units","unknown project units");
        scale=english?.3048:1;qscale=english?.028316846592:1;
    });
    need(scale&&subcritical,"subcritical plan and units required, reimport source");
    Network net;
    struct Data {vector<Point> points;vector<Roughness> rough;double left{},right{};};
    map<string,Data> data;
    query(db,"SELECT byte_end,distance,elevation FROM sections ORDER BY byte_end,point",[&](auto f){
        data[f(0)].points.push_back({number(f(1))*scale,number(f(2))*scale});
    });
    query(db,"SELECT section_end,distance,manning,flag FROM roughness ORDER BY section_end,segment",[&](auto f){
        need(number(f(3))==0,"roughness flag");data.at(f(0)).rough.push_back({number(f(1))*scale,number(f(2))});
    });
    query(db,"SELECT section_end,left_bank,right_bank FROM banks",[&](auto f){
        auto& d=data.at(f(0));d.left=number(f(1))*scale;d.right=number(f(2))*scale;
    });
    ReachId reach,outlet;
    string junction,station;
    vector<ReachId> inlets;
    size_t idx=0;
    array<double,3> lengths{};
    map<string,Scenario> profiles;
    vector<string> names;
    string profile;ReachId boundary;
    int dn=0;
    bool pending=false;
    auto endJunction=[&](){
        if(!junction.empty())need(!inlets.empty()&&idx==inlets.size()&&!outlet.first.empty(),"incomplete junction");
        inlets.clear();idx=0;outlet={};junction.clear();
    };
    query(db,"SELECT key,value FROM metadata WHERE key LIKE 'ras.%' ORDER BY id,seq",[&](auto f){
        auto k=f(0).substr(4),v=f(1);
        auto a=exchange::parts(v);
        auto id=[&](){return ReachId{a.at(0),a.at(1)};};
        if(k=="junct name"){endJunction();junction=v;}
        else if(k=="up river,reach")inlets.push_back(id());
        else if(k=="dn river,reach"){need(outlet.first.empty(),"divergent junction unsupported");outlet=id();}
        else if(k=="junc l&a"){
            need(!junction.empty()&&!outlet.first.empty()&&idx<inlets.size(),"junction order");
            need(net.links.emplace(inlets[idx++],Link{outlet,number(a.at(0))*scale,junction}).second,"duplicate upstream connection");
        }else if(k=="river reach"){
            endJunction();reach=id();need(!net.reaches.contains(reach),"duplicate reach");
        }else if(k=="type rm length l ch r"){
            need(!pending&&a.at(0)=="1","unsupported structure or incomplete cross section");
            station=a.at(1);pending=true;
            for(int i=0;i<3;i++){lengths[i]=number(a.at(i+2))*scale;need(lengths[i]>=0,"negative length");}
        }else if(k=="#sta/elev"){
            auto& d=data.at(v);
            need(pending,"unmatched section");
            net.reaches[reach].push_back({station,Channel(d.points,d.rough,d.left,d.right),lengths,-1,-1});
        }else if(k=="exp/cntr"){
            need(pending&&!net.reaches[reach].empty(),"unmatched loss coefficients");
            auto& c=net.reaches.at(reach).back();c.expansion=number(a.at(0));c.contraction=number(a.at(1));
            need(c.expansion>=0&&c.contraction>=0,"negative local loss");
            pending=false;
        }else if(k=="profile names")names=a;
        else if(k=="boundary for river rch & prof#"){
            profile=names.at(exchange::countOf(a.at(2))-1);boundary=id();dn=0;
        }else if(k=="up type"){need(number(v)==0,"unsupported upstream boundary");}
        else if(k=="dn type"){
            need(v=="0"||v=="1"||v=="2"||v=="3","unsupported boundary");dn=v[0]-'0';
            if(dn==2)profiles[profile].boundaries[boundary]={Boundary::critical,0};
        }else if(k=="dn slope"&&dn==3)profiles[profile].boundaries[boundary]={Boundary::normal,number(v)};
        else if(k=="dn known ws"&&dn==1)profiles[profile].boundaries[boundary]={Boundary::known,number(v)*scale};
    });
    endJunction();
    need(!pending&&!names.empty()&&!net.reaches.empty(),"incomplete network");
    query(db,"SELECT river,reach,station,profile,discharge FROM flows",[&](auto f){
        need(profiles[f(3)].flow[{f(0),f(1)}].emplace(f(2),number(f(4))*qscale).second,"duplicate flow");
    });
    need(set<string>(names.begin(),names.end()).size()==names.size()&&profiles.size()==names.size(),"profile layout mismatch");
    ostringstream output;
    output<<setprecision(17)<<"profile\triver\treach\tstation\tcontrol\tQ_m3s\tstage_m\tdepth_m\tenergy_m\tvelocity_ms\tFr\talpha\tSf\tlength_m\tfriction_m\tlocal_m\tresidual_m\titerations\n";
    auto simulate=[&](const string& name,Scenario sc){

        if(mode!="project"&&mode!="couple")for(auto& [id,group]:net.reaches)if(!net.links.contains(id))
            sc.boundaries[id]={mode=="normal"?Boundary::normal:mode=="critical"?Boundary::critical:Boundary::known,value};
        auto result=steady(net,sc);
        for(auto& [id,rows]:result)for(size_t i=0;i<rows.size();i++){
            auto& c=net.reaches.at(id)[i];auto& s=rows[i];
            output<<name<<'\t'<<id.first<<'\t'<<id.second<<'\t'<<c.station<<'\t'<<s.control<<'\t'<<s.q<<'\t'<<s.z<<'\t'<<s.z-c.channel.bed<<'\t'<<s.energy<<'\t'<<s.velocity<<'\t'<<s.fr<<'\t'<<s.alpha<<'\t'<<s.sf<<'\t'<<s.length<<'\t'<<s.friction<<'\t'<<s.local<<'\t'<<s.residual<<'\t'<<s.iterations<<'\n';
        }
    };
    if(mode=="couple"){
        need(value>=1&&value<=names.size()&&floor(value)==value,"profile index");
        auto model=profiles.at(names[size_t(value)-1]);
        vector<ReachId> chain;
        for(auto& [key,r]:net.reaches)if(key.first+"/"+key.second==branch)chain.push_back(key);
        need(chain.size()==1,"headwater branch");
        for(auto& [key,l]:net.links)need(l.downstream!=chain.front(),"must start at a headwater");
        while(net.links.contains(chain.back())){
            need(chain.size()<net.reaches.size(),"cycle");
            chain.push_back(net.links.at(chain.back()).downstream);
        }
        double old=model.flow.at(chain.front()).at(net.reaches.at(chain.front()).front().station);
        string row;double prev=0;size_t count=0;
        while(getline(cin,row)){
            auto tab=row.find('\t');need(tab!=string::npos,"end_s TAB Q_CMS");
            double t=number(row.substr(0,tab)),q=number(row.substr(tab+1));
            need(t>prev&&q>0&&++count<=10000&&count*data.size()<=250000,"invalid boundary or batch limit");prev=t;
            auto sc=model;
            for(auto& key:chain)for(auto& [location,v]:sc.flow.at(key))v+=q-old;
            simulate(row.substr(0,tab),move(sc));
        }
        need(count&&cin.eof(),"empty or incomplete input");
    }else for(auto& name:names)simulate(name,profiles.at(name));
    cout<<output.str();
}
