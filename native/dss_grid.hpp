#pragma once
namespace records {
struct Grid{
    int type{},kind{},x{},y{},cols{},rows{},ranges{},srs{},utc{},interval{},stamped{};
    array<char,256> unit{},source{},name{},zone{};
    array<char,16384> definition{};
    float cell{},x0{},y0{},nodata{},high{},low{},mean{};
    vector<float> levels,data;
    vector<int> counts;
    bool operator==(const Grid&)const=default;
};
inline Grid grid(dss_file* f,const string& p){
    Grid g;
    for(int load:{0,1}){
        int rc=hec_dss_gridRetrieve(f,p.c_str(),load,&g.type,&g.kind,&g.x,&g.y,&g.cols,&g.rows,
            &g.ranges,&g.srs,&g.utc,&g.interval,&g.stamped,g.unit.data(),255,g.source.data(),255,
            g.name.data(),255,g.definition.data(),16383,g.zone.data(),255,&g.cell,&g.x0,&g.y0,
            &g.nodata,&g.high,&g.low,&g.mean,g.levels.data(),int(g.levels.size()),g.counts.data(),g.data.data(),int(g.data.size()));
        require(rc==0,"grid status "+to_string(rc));
        const auto n=int64_t(g.cols)*g.rows;
        require(g.cols>0&&g.rows>0&&n<=25000000&&g.ranges>=0&&g.ranges<=100000,"grid allocation limit");
        if(!load){
            g.levels.resize(g.ranges);g.counts.resize(g.ranges);g.data.resize(size_t(n));
        }else require(size_t(n)==g.data.size()&&size_t(g.ranges)==g.levels.size(),"grid changed");
    }
    return g;
}
inline void storeGrid(dss_file* f,const string& p,Grid& g){
    auto rc=hec_dss_gridStore(f,p.c_str(),g.type,g.kind,g.x,g.y,g.cols,g.rows,g.ranges,g.srs,
        g.utc,g.interval,g.stamped,0,g.unit.data(),g.source.data(),g.name.data(),g.definition.data(),g.zone.data(),
        g.cell,g.x0,g.y0,g.nodata,g.high,g.low,g.mean,g.levels.data(),g.counts.data(),g.data.data());
    require(!rc,"grid store "+to_string(rc));
}
inline void gridCommand(int argc,wchar_t** argv,const fs::path& db){
    require(argc==4||argc==5,"grid file path [new.dss]");
    auto p=ascii(argv[3]);
    require(!p.empty()&&p.size()<390&&p.front()=='/'&&p.back()=='/'&&count(p.begin(),p.end(),'/')==7,"grid pathname");
    fs::copy_file(argv[2],db);
    File input(db,false);
    auto g=grid(input.handle,p);
    if(argc==5){
        require(!fs::exists(argv[4]),"output exists");
        auto output=db.parent_path()/"grid.dss";
        File target(output,true);
        storeGrid(target.handle,p,g);target.close();
        File check(output,false);
        auto back=grid(check.handle,p);
        require(g.data==back.data,"grid cell mismatch");
        require(g==back,"grid metadata mismatch");
        check.close();fs::copy_file(output,argv[4]);
    }
    auto valid=count_if(g.data.begin(),g.data.end(),[&](float v){return isfinite(v)&&v!=g.nodata;});
    cout<<"grid\t"<<g.cols<<'\t'<<g.rows<<'\t'<<g.unit.data()<<'\t'<<g.cell<<'\t'<<valid<<'\t'<<g.name.data()<<'\n';
}
}