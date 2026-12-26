#include "runoff.hpp"
#include <algorithm>
#include <cmath>
#include <iostream>
#include <iomanip>
#include <numeric>
namespace hydro {
using namespace std;
static void demand(bool ok,const char* s){if(!ok)throw domain_error(s);}
vector<double> clark(double dt,double tc,double R){
    demand(dt>0&&tc>0&&R>=dt/2&&tc/dt<=50000,"Clark Tc or R");
    auto area=[](double t){
        t=clamp(t,0.,1.);
        return t<=.5?sqrt(2.)*pow(t,1.5):1-sqrt(2.)*pow(1-t,1.5);
    };
    vector<double> w;
    double a=dt/(R+dt/2),last=0,total=0;
    for(int i=0;i<50000;i++){
        double input=area((i+1)*dt/tc)-area(i*dt/tc);
        double out=a*input+(1-a)*last;
        w.push_back((out+last)/2);total+=w.back();last=out;
        if((i+1)*dt>=tc&&1-total<1e-10)break;
    }
    demand(abs(total-1)<1e-9,"Clark tail too long");
    for(auto& v:w)v/=total;
    return w;
}
vector<double> muskingum(span<const double> in,double dt,double k,double x,double initial){
    demand(k>0&&dt>0&&x>=0&&x<=.5&&dt>=2*k*x&&dt<=2*k*(1-x)&&initial>=0,"require 2KX <= dt <= 2K(1-X)");
    double d=2*k*(1-x)+dt,c0=(dt-2*k*x)/d,c1=(dt+2*k*x)/d,c2=(2*k*(1-x)-dt)/d;
    double last=initial,out=initial;
    vector<double> result;
    for(double q:in){
        demand(isfinite(q)&&q>=0,"invalid inflow");
        out=c0*q+c1*last+c2*out;last=q;
        demand(isfinite(out)&&out>=0,"invalid routed flow");
        result.push_back(out);
    }
    return result;
}
void event_stream(span<const double> p){
    demand(p.size()==10||p.size()==12,"event parameters");
    double dt=p[0],base=p[8],decay=p[9];
    demand(dt>=1&&dt<=86400&&floor(dt)==dt&&base>=0&&decay>0&&decay<=1,"step or baseflow");
    TimeSeries rain;rain.kind=Kind::period_total;rain.unit=Unit::mm;rain.step=chrono::seconds(int(dt));
    string line;
    while(getline(cin,line)){
        size_t n=0;double v=stod(line,&n);
        demand(n==line.size()&&isfinite(v)&&v>=0&&rain.values.size()<100000,"invalid rainfall");
        rain.values.push_back(v);
    }
    demand(cin.eof(),"input failed");
    auto weights=clark(dt,p[4],p[5]);
    auto effective=rain;
    if(p.size()==12){
        double remain=p[10],rate=p[11];
        demand(remain>=0&&rate>=0,"initial and constant parameters");
        for(double& r:effective.values){
            double initial=min(remain,r);remain-=initial;
            r=max(0.,r-initial-rate*dt/3600);
        }
    }
    auto e=runoff(effective,p.size()==12?100:p[1],p.size()==12?0:p[2],p[3],weights);
    auto& direct=e.outflow.values;
    double factor=pow(decay,dt/86400);
    double c2=(2*p[6]*(1-p[7])-dt)/(2*p[6]*(1-p[7])+dt);
    demand(c2>=0&&c2<1,"unstable routing");
    double tail=c2==0?2:ceil(log(1e-11)/log(c2))+2;
    demand(tail+direct.size()<=100000,"routing tail too long");
    direct.resize(direct.size()+size_t(tail),0);
    vector<double> inflow;
    for(size_t i=0;i<direct.size();i++)inflow.push_back(direct[i]+base*pow(factor,double(i+1)));
    auto q=muskingum(inflow,dt,p[6],p[7],base);
    cout<<setprecision(17)<<"end_s\train_mm\tloss_mm\texcess_mm\tdirect_m3s\tbase_m3s\tinflow_m3s\tflow_m3s\n";
    for(size_t i=0;i<q.size();i++){
        double r=i<rain.values.size()?rain.values[i]:0;
        double x=i<rain.values.size()?e.excess.values[i]:0;
        cout<<dt*(i+1)<<'\t'<<r<<'\t'<<r-x<<'\t'<<x<<'\t'<<direct[i]<<'\t'<<inflow[i]-direct[i]<<'\t'<<inflow[i]<<'\t'<<q[i]<<'\n';
    }
}
}
