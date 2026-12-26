#include "core.hpp"
#include <iostream>
#include <iomanip>
#include <cmath>
#include <algorithm>
using namespace hydro;
using namespace std::chrono_literals;
static double sequential(const Flow& f){
    const auto dt=std::chrono::duration<double>(f.step).count();
    double sum=0;
    for(double x:f.values) sum+=x*dt;
    return sum;
}
template<class F> static double median(F fun,const Flow& q,double& result){
    std::vector<double> ms;
    using clock=std::chrono::steady_clock;
    for(int i=0;i<9;i++){
        auto start=clock::now();
        result=fun(q);
        ms.push_back(std::chrono::duration<double,std::milli>(clock::now()-start).count());
        if(!std::isfinite(result))throw std::runtime_error("overflow");
    }
    std::sort(ms.begin(),ms.end());
    return ms[4];
}
int main(){
    Flow q;
    q.kind=Kind::mean_end;
    std::cout<<std::setprecision(17)<<"case,expected,ordinary,native,ordinary_ms,native_ms\n";
    for(int i=0;i<2;i++){
        q.values.clear();
        q.step=i?1s:60s;
        if(i) for(int j=0;j<100000;j++)q.values.insert(q.values.end(),{1e16,1,-1e16});
        else q.values.assign(100000,.101);
        double a=0,b=0;
        auto t1=median(sequential,q,a);
        auto t2=median([](const Flow& f){return integrate(f).cubic_metres;},q,b);
        auto expected=i?100000:606000;
        std::cout<<(i?"cancellation":"steady")<<","<<expected<<","<<a<<","<<b<<","<<t1<<","<<t2<<"\n";
        if(std::abs(b-expected)>1e-9)return 1;
    }
}