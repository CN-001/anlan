#pragma once
// One level pool can connect to many cells, even on different branches.
// Curve ordinates are SI volumes. Never extrapolate storage.
struct LevelPool {
    std::vector<double> h,v;
    double volume{},trial{},inflow{},exchange{};
    SideControl forcing;
    std::vector<std::pair<XS*,SideControl*>> links;
    double stage(double value)const{
        check(value>=v.front()&&value<=v.back(),"storage outside surveyed curve");
        auto i=std::min(v.size()-1,size_t(std::upper_bound(v.begin(),v.end(),value)-v.begin()));
        return std::lerp(h[i-1],h[i],(value-v[i-1])/(v[i]-v[i-1]));
    }
    void begin(double a,double b){
        inflow=(forcing.integral(b)-forcing.integral(a))/(b-a);
        trial=volume;
    }
    void apply(){
        double z=stage(trial);
        for(auto [x,c]:links)c->poolStage=z;
    }
    bool correct(double dt){
        exchange=0;
        for(auto [x,c]:links)exchange+=c->flux(x->H,x->clock).first;
        double target=volume+dt*(inflow-exchange);
        if(std::abs(target-trial)<1e-7&&target>=v.front()&&target<=v.back()){
            trial=target;return true;
        }
        trial=target;
        return false;
    }
};
static void series211(SideControl& item,int& remaining,double duration){
    int samples=count(2,remaining);remaining-=samples;
    for(int j=0;j<samples;++j){
        double t=number(),v=number();
        check(j?t>item.at.back():t==0,"forcing time axis");
        item.volume.push_back(j?item.volume.back()+.5*(t-item.at.back())*(v+item.value.back()):0.);
        item.at.push_back(t);item.value.push_back(v);
    }
    check(item.at.back()>=duration,"forcing coverage");
}
