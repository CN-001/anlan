#include "dynamic.hpp"
#include <iostream>
#include <sstream>
#include <iomanip>
#include <string>
using namespace hydro::dynamic;
static double number(){
    double x;
    check(bool(std::cin>>x)&&std::isfinite(x),"missing or invalid number");
    return x;
}
static int count(int low,int high){
    double n=number();
    check(n>=low&&n<=high&&floor(n)==n,"integer outside range");
    return int(n);
}
#include "ledger27.hpp"
#include "box_io.hpp"
#include "htab24.hpp"
#include "wet24.hpp"
static void network(std::ostream& out,int steps,double dt,bool means,bool high){
    int m=count(1,1000);
    std::vector<Reach> net(m);
    int total=0;
    for(int i=0;i<m;++i){
        auto& r=net[i];
        r.muscl=high;
        r.downstream=count(-1,m-1);
        check(r.downstream==-1||r.downstream>i,"topological order");
        r.width=number();
        check(r.width>0,"width");
        int n=count(2,100000);
        total+=n;
        check(total<=100000&&1LL*steps*total<=2000000,"output limit");
        r.edges.resize(n+1);
        for(int j=0;j<n;++j){
            Cell a{number(),number(),number(),{number(),number()/r.width}};
            check(a.dx>0&&a.n>=0&&(high?(a.u.h>=0&&(a.u.h>1e-8||a.u.q==0)):a.u.h>1e-6),"geometry");
            r.cells.push_back(a);
        }
    }
    out<<"end_s\treach\tcell\tstage_m\tQ_m3s\tout_mean_m3s\tstorage_m3\tbalance_m3\n";
    std::vector<double> q(m),z(m),prev(m),tail(m),input(m),exitVolume(m);
    auto read=[&](){for(int i=0;i<m;++i){q[i]=number();z[i]=number();check(q[i]>=0,"negative source");}};
    read();
    long long work=0;
    for(int k=1;k<=steps;++k){
        prev=q;tail=z;read();
        double balance=0;
        for(auto& r:net)balance+=r.volume();
        std::fill(exitVolume.begin(),exitVolume.end(),0);
        for(double t=0;t<dt;){
            double sub=dt-t;
            for(int i=0;i<m;++i){
                auto& r=net[i];
                sub=std::min(sub,r.limit());
                if(high){
                    double speed=2*std::cbrt(g*std::max(prev[i],q[i])/r.width);
                    if(speed>0)sub=std::min(sub,.4*r.cells.front().dx/speed);
                    double h=std::max(tail[i],z[i])-r.cells.back().z;
                    if(r.downstream<0&&h>0)sub=std::min(sub,.12*r.cells.back().dx/sqrt(g*h));
                }
            }
            work+=total;
            check(t+sub>t&&work<2000000000LL,"CFL budget");
            double f=(t+sub/2)/dt;
            for(int i=0;i<m;++i){
                input[i]=means?q[i]:std::lerp(prev[i],q[i],f);
                balance+=sub*input[i];
            }
            for(int i=0;i<m;++i){
                auto& r=net[i];
                int d=r.downstream;
                double flux=r.advance(sub,input[i],std::lerp(tail[i],z[i],f),d<0);
                exitVolume[i]+=sub*flux;
                if(d<0)balance-=sub*flux;
                else {check(flux>=0,"junction reversal");input[d]+=flux;}
            }
            t+=sub;
        }
        for(auto& r:net)balance-=r.volume();
        check(std::isfinite(balance),"volume overflow");
        for(int i=0;i<m;++i){
            auto& r=net[i];double storage=r.volume();
            int j=0;
            for(auto& a:r.cells)
                out<<k*dt<<'\t'<<i<<'\t'<<j++<<'\t'<<a.z+a.u.h<<'\t'<<a.u.q*r.width<<'\t'<<exitVolume[i]/dt<<'\t'<<storage<<'\t'<<balance<<'\n';
        }
    }
}
int main(int argc,char** argv){
    try{
        check(argc==2,"box | wave | mean | muscl | muscl-mean | cunge | pool");
        std::string mode=argv[1];
        std::ostringstream out;out<<std::setprecision(16);
        int steps=count(1,100000);
        double dt=number();check(dt>0&&std::isfinite(dt*steps),"time step");
        if(mode=="wet24"||mode=="wet25")wet24::run(out,steps,dt,mode=="wet25");
        else if(mode=="htab219")hydraulicTable(out,steps,dt,true,true);
        else if(mode=="htab24"||mode=="htab26")hydraulicTable(out,steps,dt,mode=="htab26");
        else if(mode=="lateral24")boxRun(out,steps,dt,false,true,true,false,true,true);
        else if(mode=="river222")boxRun(out,steps,dt,false,false,true,false,true,false,false,false,false,false,true);
        else if(mode=="box29init")boxRun(out,steps,dt,false,true,true,false,false,false,false,false,false,false,true);
        else if(mode=="steady210")boxRun(out,steps,dt,false,true,true,false,false,false,false,false,false,false,true,true);
        else if(mode=="network210")boxRun(out,steps,dt,false,true,true,false,false,false,false,false,false,false,false,true);
        else if(mode=="reach210")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,true);
        else if(mode=="pool212")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,true,false,true,false,true);
        else if(mode=="sub212")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,true,false,true,false,true,false,true);
        else if(mode=="loss212")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true,false,false,false,true);
        else if(mode=="loss213")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true,false,false,false,true,false,true);
        else if(mode=="loss219")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true,false,false,false,true,false,true,false,false,false,true);
        else if(mode=="loss215")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true,false,false,false,true,false,true,false,false,true);
        else if(mode=="loss214")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true,false,false,false,true,false,true,true);
        else if(mode=="pool211")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,true,false,true);
        else if(mode=="loss211")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true,false,true);
        else if(mode=="loss210")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,true);
        else if(mode=="culvert215")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true,false,false,false,false,false,false,false,false,false,false,true);
        else if(mode=="box29")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true,true);
        else if(mode=="box27")boxRun(out,steps,dt,false,true,true,false,true,false,true,true,true);
        else if(mode=="box26")boxRun(out,steps,dt,false,true,true,false,true,false,true,true);
        else if(mode=="box24")boxRun(out,steps,dt,false,true,true,false,true,false,true);
        else if(mode=="box23")boxRun(out,steps,dt,false,true,true,false,true);
        else if(mode=="box"||mode=="box-mean"||mode=="box20"||mode=="box21"||mode=="box22")boxRun(out,steps,dt,mode=="box-mean",mode=="box20"||mode=="box21"||mode=="box22",mode=="box21"||mode=="box22",mode=="box22");
        else if(mode=="wave"||mode=="mean"||mode=="muscl"||mode=="muscl-mean")
            network(out,steps,dt,mode=="mean"||mode=="muscl-mean",mode.starts_with("muscl"));
        else if(mode=="cunge"){
            double dx=number(),w=number(),h=number(),s=number(),n=number();
            auto c=Cunge::rectangular(dx,w,h,s,n);
            double last=number(),q=last;check(q>=0,"initial flow");
            out<<"end_s\tflow_m3s\tK_s\tX\n";
            for(int i=1;i<=steps;++i){
                double in=number();check(in>=0,"inflow");
                q=c.next(dt,last,in,q);last=in;
                check(std::isfinite(q),"Cunge overflow");
                out<<i*dt<<'\t'<<q<<'\t'<<c.k<<'\t'<<c.x<<'\n';
            }
        }else if(mode=="pool"){
            int n=count(2,100000);
            std::vector<Rating> table;
            for(int j=0;j<n;++j){
                Rating a{number(),number(),number()};
                check(a.s>=0&&a.q>=0&&(j==0||(a.z>table.back().z&&a.s>table.back().s&&a.q>=table.back().q)),"rating order");
                table.push_back(a);
            }
            auto a=pool(table,number(),0);
            double last=number();check(last>=0,"initial flow");
            out<<"end_s\tstage_m\tstorage_m3\tflow_m3s\n";
            for(int i=1;i<=steps;++i){
                double in=number();check(in>=0,"inflow");
                a=pool(table,a.s+dt/2*(last+in-a.q),dt/2);last=in;
                out<<i*dt<<'\t'<<a.z<<'\t'<<a.s<<'\t'<<a.q<<'\n';
            }
        }else throw std::runtime_error("unknown solver");
        std::cin>>std::ws;check(std::cin.eof(),"extra input");
        std::cout<<out.str();
    }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
