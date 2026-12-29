#include "runoff.hpp"
#include <numeric>
#include <cmath>
#include <algorithm>
#include <iostream>
#include <iomanip>
namespace hydro {
using namespace std;
static void valid(bool ok,const char* msg){if(!ok)throw invalid_argument(msg);}
vector<double> triangular_weights(double lag,double dt){
    valid(isfinite(lag)&&lag>=0&&isfinite(dt)&&dt>0,"lag and step");
    // Integral of a unit-area triangle. Bin volumes define interval means.
    double tp=lag+dt/2,base=8*tp/3;
    valid(isfinite(base)&&base/dt<=100000,"unit hydrograph size");
    auto cdf=[&](double t){
        if(t>=base)return 1.;
        if(t<=tp)return (t/base)*(t/tp);
        return 1-((base-t)/base)*((base-t)/(base-tp));
    };
    vector<double> w(size_t(ceil(base/dt)));
    for(size_t i=0;i<w.size();++i)w[i]=cdf(double(i+1)*dt)-cdf(double(i)*dt);
    return w;
}
EventRunoff runoff(const TimeSeries& rain,double cn,double ratio,double area,span<const double> w){
    rain.validate();
    valid(rain.offsets.empty()&&rain.kind==Kind::period_total&&measure(rain.unit).dimension==Dimension::length,"expected regular incremental depth");
    valid(rain.notes.empty()&&none_of(rain.quality.begin(),rain.quality.end(),[](int x){return x!=0;}),"review flagged rain");
    valid(cn>0&&cn<=100&&ratio>=0&&ratio<=1&&area>0&&isfinite(area),"CN, Ia/S or basin area");
    valid(!w.empty()&&w.size()<=100000&&rain.values.size()<=100000&&rain.values.size()<=50000000/w.size(),"event convolution limit");
    valid(all_of(w.begin(),w.end(),[](double x){return isfinite(x)&&x>=0;})&&abs(accumulate(w.begin(),w.end(),0.)-1)<1e-10,"invalid unit hydrograph");
    double storage=254*(100-cn)/cn,ia=ratio*storage;
    valid(isfinite(storage),"retention overflow");
    double dt=chrono::duration<double>(rain.step).count();
    EventRunoff r;
    for(auto t:{&r.loss,&r.excess,&r.outflow}){
        t->step=rain.step;t->origin=rain.origin;t->local_origin=rain.local_origin;t->zone=rain.zone;
        t->unit=Unit::mm;t->kind=Kind::period_total;
    }
    r.outflow.kind=Kind::mean_end;r.outflow.unit=Unit::cms;
    r.outflow.values.assign(rain.values.size()+w.size()-1,0.);
    double total=0,previous=0;
    for(size_t i=0;i<rain.values.size();i++){
        valid(rain.missing.empty()||!rain.missing[i],"missing rainfall");
        double depth=convert(rain.values[i],rain.unit,Unit::mm);
        valid(depth>=0,"negative rainfall");total+=depth;
        double x=max(0.,total-ia);
        double cumulative=x>0?x*(x/(x+storage)):0;
        double delta=cumulative-previous;
        valid(isfinite(delta)&&delta>=-1e-10&&delta<=depth+1e-10,"runoff increment");
        delta=clamp(delta,0.,depth);previous=cumulative;
        r.excess.values.push_back(delta);r.loss.values.push_back(depth-delta);
        if(delta>0)for(size_t j=0;j<w.size();j++)r.outflow.values[i+j]+=delta*area*1000/dt*w[j];
    }
    auto volume=integrate(r.outflow).cubic_metres;
    valid(isfinite(previous*area*1000)&&abs(volume-previous*area*1000)<=1e-9*max(1.,volume),"event water balance");
    return r;
}
void runoff_stream(double step,double cn,double ratio,double area,double lag){
    valid(step>=1&&step<=86400&&step==floor(step),"step seconds");
    TimeSeries rain;rain.step=chrono::seconds(int(step));rain.unit=Unit::mm;rain.kind=Kind::period_total;
    string line;
    while(getline(cin,line)){
        size_t n=0;double x=stod(line,&n);
        valid(n==line.size()&&rain.values.size()<100000,"invalid rain input");
        rain.values.push_back(x);
    }
    valid(cin.eof(),"rain input");
    auto result=runoff(rain,cn,ratio,area,triangular_weights(lag,step));
    cout<<setprecision(17)<<"end_s\train_mm\tloss_mm\texcess_mm\tflow_m3s\n";
    for(size_t i=0;i<result.outflow.values.size();++i){
        cout<<double(i+1)*step<<'\t';
        if(i<rain.values.size())cout<<rain.values[i]<<'\t'<<result.loss.values[i]<<'\t'<<result.excess.values[i];
        else cout<<"0\t0\t0";
        cout<<'\t'<<result.outflow.values[i]<<'\n';
    }
}
}
