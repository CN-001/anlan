#include "project.hpp"
#include "core.hpp"
#include <iostream>
#include <iomanip>
#include "hydraulics.hpp"
#include "runoff.hpp"
#include "steady.hpp"
#include <cmath>
#include <algorithm>
#include <windows.h>
using namespace hydro;
using namespace std::chrono_literals;
static void require(bool ok){if(!ok)throw std::runtime_error("check failed");}
template<class F> void rejects(F f){
    try{f();}catch(const std::exception&){return;}
    throw std::runtime_error("expected rejection");
}
static void test(){
    TimeSeries storm;storm.step=1h;storm.kind=Kind::period_total;storm.unit=Unit::mm;storm.values={10,20,0};
    auto event=runoff(storm,100,.2,1,std::array{.25,.75});
    require(event.excess.values==storm.values&&event.outflow.values.size()==4&&std::abs(integrate(event.outflow).cubic_metres-30000)<1e-8);
    require(integrate(runoff(storm,30,.2,1,std::array{1.}).outflow).cubic_metres==0);
    rejects([&]{runoff(storm,0,.2,1,std::array{1.});});
    rejects([&]{runoff(storm,90,.2,1,std::array{.2});});
    Channel rect(std::vector<Point>{{0,4},{0,0},{4,0},{4,4}},std::vector<Roughness>{{0,.04}},0,4);
    Network net;ReachId id{"Canal","Test"};
    net.reaches[id]={{"2",rect,{100,100,100},.3,.1},{"1",rect,{0,0,0},.3,.1}};
    Scenario sc;sc.flow[id]["2"]=5;sc.boundaries[id]={Boundary::normal,.000625};
    auto line=steady(net,sc).at(id);
    require(std::abs(line[1].z-2)<1e-8&&std::abs(line[0].residual)<1e-8&&line[0].z>2);
    sc.boundaries.clear();rejects([&]{steady(net,sc);});
    net.links[id]={id,1,"loop"};rejects([&]{steady(net,sc);});
    auto full=rect.at(2);
    require(full.area==8&&full.perimeter==8&&std::abs(full.K-200)<1e-12);
    auto normal=rect.solve(20,.01,false),critical=rect.solve(20,.01,true);
    require(normal.size()==1&&std::abs(normal.front().stage-2)<1e-9);
    require(critical.size()==1&&std::abs(critical.front().stage-std::cbrt(25/9.80665))<1e-9);
    require(rect.solve(1e8,.01,false).empty());
    rejects([&]{rect.solve(20,0,false);});
    rejects([]{manning(10,5,0);});
    Channel bench(std::vector<Point>{{0,4},{0,0},{2,0},{2,1},{22,1},{22,4}},
        std::vector<Roughness>{{0,.03}},0,22);
    require(bench.solve(4,.001,true).size()==2);
    require(bench.solve(1,.001,false).size()==2);
    Channel split(std::vector<Point>{{0,4},{0,0},{4,0},{4,4}},
        std::vector<Roughness>{{0,.04},{1,.025},{3,.05}},1,3);
    auto divided=split.at(2);
    require(std::abs(divided.zones[0]-manning(2,3,.04))<1e-10&&
        std::abs(divided.zones[1]-manning(4,2,.025))<1e-10&&
        std::abs(divided.zones[2]-manning(2,3,.05))<1e-10);
    auto w=wet_section(std::vector<Point>{{0,3},{0,0},{4,0},{4,3}},2);
    require(w.area==8&&w.perimeter==8&&w.width==4&&w.radius==1);
    auto t=wet_section(std::vector<Point>{{0,2},{2,0},{4,2}},1);
    require(t.area==1&&t.width==2&&std::abs(t.perimeter-2*std::sqrt(2.))<1e-14);
    auto dry=wet_section(std::vector<Point>{{0,0},{3,0}},0);
    require(dry.area==0&&dry.radius==0);
    rejects([]{wet_section(std::vector<Point>{{1,2},{0,0}},1);});
    TimeSeries rain;rain.values={1,-999};rain.missing={false,true};rain.step=1h;
    rain.unit=Unit::inches;rain.kind=Kind::period_total;rain.to(Unit::mm);
    require(std::abs(rain.values[0]-25.4)<1e-12&&rain.values[1]==-999);
    rejects([&]{integrate(rain);});
    rejects([&]{rain.to(Unit::cms);});
    TimeSeries samples;samples.step=1h;samples.values={1,2,4,2,3};
    auto coarse=resample(samples,2h),fine=resample(samples,30min);
    require(coarse.kind==Kind::mean_end&&coarse.values.size()==2&&fine.values.size()==9);
    require(integrate(samples).cubic_metres==integrate(coarse).cubic_metres&&integrate(samples).cubic_metres==integrate(fine).cubic_metres);
    samples.missing={false,true,false,false,false};
    require(resample(samples,2h).missing[0]&&resample(samples,30min).missing[3]);
    rejects([&]{resample(samples,3h);});
    samples.quality={1,0,0,0,0};rejects([&]{resample(samples,2h);});
    Flow s;
    s.values={0,10,0};s.step=60s;
    require(integrate(s).cubic_metres==600);
    s.step=0s;s.offsets={0s,20s,60s};
    require(integrate(s).cubic_metres==300);
    s.offsets[2]=20s; rejects([&]{integrate(s);});
    s.offsets.clear();s.step=100ms;s.values={1e308,1e308};
    require(std::abs(integrate(s).cubic_metres/1e307-1)<1e-14);
    s.kind=Kind::mean_end;s.step=1s;s.values={1e16,1,-1e16};
    require(integrate(s).cubic_metres==1);
    s.values.assign(100000,.101);s.step=60s;
    require(std::abs(integrate(s).cubic_metres-606000)<1e-9);
    s.values={1};s.step=1s;s.unit=Unit::cfs;
    require(integrate(s).cubic_metres==.028316846592);
    s.missing={true};rejects([&]{integrate(s);});
    s.missing.clear();s.values={1000};s.unit=Unit::litres_per_second;
    Graph g;
    g.source("q",s);g.source("other",s);
    g.add("v",{"q"},flow_volume());g.add("v2",{"other"},flow_volume());
    auto a=g.get("v"),b=g.get("v2");
    require(a==g.get("v")&&std::get<Volume>(*a).cubic_metres==1);
    s.values={2000};g.source("q",s);
    rejects([&]{g.trace("v");});
    require(b==g.get("v2")&&std::get<Volume>(*g.get("v")).cubic_metres==2);
    require(g.trace("v").size()==2&&std::get<Volume>(*a).cubic_metres==1);
    rejects([&]{g.add("x",{"x"},flow_volume());});
    std::cout<<"core ok\n";
}
static void bench(){
    using Clock=std::chrono::steady_clock;
    std::cout<<"samples,total_m3,cold_ms,warm_ns\n";
    for(int n:{100000,1000000,10000000}){
        TimeSeries storm;storm.step=1h;storm.kind=Kind::period_total;storm.unit=Unit::mm;storm.values={10,20,0};
    auto event=runoff(storm,100,.2,1,std::array{.25,.75});
    require(event.excess.values==storm.values&&event.outflow.values.size()==4&&std::abs(integrate(event.outflow).cubic_metres-30000)<1e-8);
    require(integrate(runoff(storm,30,.2,1,std::array{1.}).outflow).cubic_metres==0);
    rejects([&]{runoff(storm,0,.2,1,std::array{1.});});
    rejects([&]{runoff(storm,90,.2,1,std::array{.2});});
    Channel rect(std::vector<Point>{{0,4},{0,0},{4,0},{4,4}},std::vector<Roughness>{{0,.04}},0,4);
    Network net;ReachId id{"Canal","Test"};
    net.reaches[id]={{"2",rect,{100,100,100},.3,.1},{"1",rect,{0,0,0},.3,.1}};
    Scenario sc;sc.flow[id]["2"]=5;sc.boundaries[id]={Boundary::normal,.000625};
    auto line=steady(net,sc).at(id);
    require(std::abs(line[1].z-2)<1e-8&&std::abs(line[0].residual)<1e-8&&line[0].z>2);
    sc.boundaries.clear();rejects([&]{steady(net,sc);});
    net.links[id]={id,1,"loop"};rejects([&]{steady(net,sc);});
    auto full=rect.at(2);
    require(full.area==8&&full.perimeter==8&&std::abs(full.K-200)<1e-12);
    auto normal=rect.solve(20,.01,false),critical=rect.solve(20,.01,true);
    require(normal.size()==1&&std::abs(normal.front().stage-2)<1e-9);
    require(critical.size()==1&&std::abs(critical.front().stage-std::cbrt(25/9.80665))<1e-9);
    require(rect.solve(1e8,.01,false).empty());
    rejects([&]{rect.solve(20,0,false);});
    rejects([]{manning(10,5,0);});
    Channel bench(std::vector<Point>{{0,4},{0,0},{2,0},{2,1},{22,1},{22,4}},
        std::vector<Roughness>{{0,.03}},0,22);
    require(bench.solve(4,.001,true).size()==2);
    require(bench.solve(1,.001,false).size()==2);
    Channel split(std::vector<Point>{{0,4},{0,0},{4,0},{4,4}},
        std::vector<Roughness>{{0,.04},{1,.025},{3,.05}},1,3);
    auto divided=split.at(2);
    require(std::abs(divided.zones[0]-manning(2,3,.04))<1e-10&&
        std::abs(divided.zones[1]-manning(4,2,.025))<1e-10&&
        std::abs(divided.zones[2]-manning(2,3,.05))<1e-10);
    auto w=wet_section(std::vector<Point>{{0,3},{0,0},{4,0},{4,3}},2);
    require(w.area==8&&w.perimeter==8&&w.width==4&&w.radius==1);
    auto t=wet_section(std::vector<Point>{{0,2},{2,0},{4,2}},1);
    require(t.area==1&&t.width==2&&std::abs(t.perimeter-2*std::sqrt(2.))<1e-14);
    auto dry=wet_section(std::vector<Point>{{0,0},{3,0}},0);
    require(dry.area==0&&dry.radius==0);
    rejects([]{wet_section(std::vector<Point>{{1,2},{0,0}},1);});
    TimeSeries rain;rain.values={1,-999};rain.missing={false,true};rain.step=1h;
    rain.unit=Unit::inches;rain.kind=Kind::period_total;rain.to(Unit::mm);
    require(std::abs(rain.values[0]-25.4)<1e-12&&rain.values[1]==-999);
    rejects([&]{integrate(rain);});
    rejects([&]{rain.to(Unit::cms);});
    TimeSeries samples;samples.step=1h;samples.values={1,2,4,2,3};
    auto coarse=resample(samples,2h),fine=resample(samples,30min);
    require(coarse.kind==Kind::mean_end&&coarse.values.size()==2&&fine.values.size()==9);
    require(integrate(samples).cubic_metres==integrate(coarse).cubic_metres&&integrate(samples).cubic_metres==integrate(fine).cubic_metres);
    samples.missing={false,true,false,false,false};
    require(resample(samples,2h).missing[0]&&resample(samples,30min).missing[3]);
    rejects([&]{resample(samples,3h);});
    samples.quality={1,0,0,0,0};rejects([&]{resample(samples,2h);});
    Flow s;s.step=60s;s.kind=Kind::mean_start;s.values.assign(n,.101);
        Graph g;g.source("q",std::move(s));g.add("v",{"q"},flow_volume());
        std::vector<double> times;
        double v=0;
        for(int i=0;i<7;i++){
            auto start=Clock::now();
            v=std::get<Volume>(*g.get("v")).cubic_metres;
            times.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
            if(i<6){
                Flow next;next.step=60s;next.kind=Kind::mean_start;next.values.assign(n,.101);
                g.source("q",std::move(next));
            }
        }
        std::sort(times.begin(),times.end());
        auto start=Clock::now();
        double sum=0;
        for(int i=0;i<100000;i++)sum+=std::get<Volume>(*g.get("v")).cubic_metres;
        double ns=std::chrono::duration<double,std::nano>(Clock::now()-start).count()/100000;
        require(std::abs(sum/v-100000)<1e-4&&std::abs(v-n*6.06)<1e-6);
        std::cout.precision(14);
        std::cout<<n<<","<<v<<","<<times[3]<<","<<ns<<"\n";
    }
}
int wmain(int argc,wchar_t** argv){
    SetConsoleOutputCP(CP_UTF8);
    try{
        std::wstring op=argc>1?argv[1]:L"";
        auto number=[](std::wstring s){size_t n=0;double x=std::stod(s,&n);require(n==s.size()&&std::isfinite(x));return x;};
        auto label=[](std::wstring s){std::string out;for(auto c:s){require(c<128);out+=char(c);}return out;};
        if(op==L"event"&&(argc==12||argc==14)){
            std::vector<double> p;
            for(int i=2;i<argc;i++)p.push_back(number(argv[i]));
            event_stream(p);
        }else if(op==L"couple"&&argc==5)steady_project(argv[2],"couple",number(argv[4]),label(argv[3]));
        else if(op==L"attributes"&&argc==5)attributes(argv[2],argv[3],label(argv[4]));
        else if(op==L"runoff"&&argc==7)runoff_stream(number(argv[2]),number(argv[3]),number(argv[4]),number(argv[5]),number(argv[6]));
        else if(op==L"steady"&&(argc==3||argc==4||argc==5)){
            auto mode=argc>3?label(argv[3]):"project";
            require((argc==3)||(argc==4&&mode=="critical")||(argc==5&&(mode=="stage"||mode=="normal")));
            steady_project(argv[2],mode,argc==5?number(argv[4]):0);
        }
        else if((op==L"table"||op==L"depth")&&argc==6){
            auto slope=number(argv[4]),x=number(argv[5]);
            if(slope<=0||x<=0||(op==L"table"&&(x>256||x!=std::floor(x))))
                throw std::invalid_argument("positive slope and discharge or 1..256 subdivisions required");
            sections(argv[2],op==L"table"?x:0,label(argv[3]),slope,op==L"depth"?x:0);
        }
        else if(op==L"convert"&&argc==5)std::cout<<std::setprecision(17)<<convert(number(argv[2]),parse_unit(label(argv[3])),parse_unit(label(argv[4])))<<"\n";
        else if(op==L"section"&&argc==5)sections(argv[2],number(argv[3]),label(argv[4]));
        else if(op==L"test"&&argc==2)test();
        else if(op==L"bench"&&argc==2)bench();
        else if(op==L"import"&&argc==4)import_project(argv[2],argv[3]);
        else if(op==L"inspect"&&argc==3)inspect_project(argv[2]);
        else if(op==L"volume"&&argc==3)calculate(argv[2]);
        else throw std::runtime_error("hydro attributes DB ID ENCODING | runoff DT_S CN IA_RATIO KM2 LAG_S | steady DB [critical|stage M|normal S] | table DB UNIT SLOPE PARTS | depth DB UNIT SLOPE Q_CMS | section DB STAGE UNIT | convert VALUE FROM TO | import DIR DB | inspect DB | volume CSV | bench | test");
    }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}