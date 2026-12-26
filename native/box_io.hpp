#pragma once
#include "box.hpp"
static void boxRun(std::ostream& out,int steps,double dt,bool mean,bool weighted,bool compound){
    int m=count(1,1000),parts=count(1,100000);
    Box solver;solver.areaWeighted=weighted;solver.adaptive=compound;
    solver.limit=number();solver.power=number();solver.transition=number();
    check(solver.transition>0&&solver.limit>=0&&solver.power>=1&&solver.power<=128,"LPI parameters");
    int total=0,points=0;
    for(int i=0;i<m;i++){
        Branch r;
        r.down=count(-1,m-1);
        check(r.down<0||r.down>i,"expected downstream order");
        int n=count(2,100000);
        total+=n;
        check(1LL*total*steps<=2000000&&1LL*total*steps*parts<=100000000,"box budget");
        for(int j=0;j<n;j++){
            XS x{};
            x.dx=number();x.z=number();x.n=number();x.w=number();x.H=number();x.Q=number();
            check((j==n-1?x.dx==0:x.dx>0)&&x.n>=0&&x.w>=0,"box geometry");
            if(!x.w){
                int p=count(2,10000);points+=p;check(points<=250000,"profile budget");
                for(int k=0;k<p;k++)x.profile.push_back({number(),number()});
            }
            if(compound&&!x.w){
                x.flood.walls=count(0,1)!=0;
                int zones=count(1,1000);
                for(int k=0;k<zones;++k)x.flood.zones.push_back({number(),number(),{}});
                x.flood.build(x.profile);
            }
            x.at(x.H,x.Q);r.xs.push_back(std::move(x));
        }
        if(compound){
            int nrc=count(0,10000);
            check(nrc==0||(nrc>=2&&r.down<0),"outlet rating required");
            auto& curve=r.rating.nodes;
            for(int k=0;k<nrc;++k){
                hydro::Point pt{number(),number()};
                check(!k||(pt.x>curve.back().x&&pt.z>=curve.back().z),"rating order");
                curve.push_back(pt);
            }
        }
        solver.net.push_back(std::move(r));
    }
    auto volume=[](const Branch& r){
        double v=0,a=0;
        for(size_t j=0;j<r.xs.size();++j){
            auto& x=r.xs[j];double b=x.at(x.H,x.Q).A;
            if(j)v+=(a+b)*.5*r.xs[j-1].dx;
            a=b;
        }
        return v;
    };
    std::vector<double> q(m),z(m),u(m),v(m);
    auto read=[&](){for(int i=0;i<m;i++){q[i]=number();z[i]=number();}};
    read();
    out<<"end_s\treach\tcell\tstage_m\tQ_m3s\tout_mean_m3s\tstorage_m3\tbalance_m3";
    if(compound)out<<"\tsubsteps\tretries\titerations\textended";
    out<<"\n";
    for(int k=1;k<=steps;++k){
        auto prev=q,tail=z;read();
        double balance=0;
        for(auto& r:solver.net){balance+=volume(r);r.exit=0;}
        int retries=0,accepted=0;solver.iterations=0;
        std::vector<State> rollback;
        if(compound)rollback.reserve(total);
        auto advance=[&](auto&& self,double begin,double end,int depth)->void{
            double seconds=dt*(end-begin);
            for(int i=0;i<m;++i){
                u[i]=mean?q[i]:std::lerp(prev[i],q[i],end);
                v[i]=std::lerp(tail[i],z[i],end);
            }
            if(compound){
                rollback.clear();
                for(auto& r:solver.net)for(auto& x:r.xs)rollback.push_back({x.H,x.Q});
            }
            try{solver.step(seconds,u,v);}
            catch(const std::runtime_error&){
                if(!compound||depth>=7||++retries>1024)throw;
                size_t j=0;
                for(auto& r:solver.net)for(auto& x:r.xs){
                    x.H=rollback[j].h;x.Q=rollback[j++].q;
                }
                double mid=(begin+end)*.5;
                self(self,begin,mid,depth+1);self(self,mid,end,depth+1);return;
            }
            ++accepted;
            for(auto in:u)balance+=in*seconds;
            for(auto& r:solver.net)r.exit+=r.xs.back().Q*seconds/dt;
        };
        for(int j=1;j<=parts;++j){
            try{advance(advance,double(j-1)/parts,double(j)/parts,0);}
            catch(...){std::cerr<<k<<" "<<j<<" ";throw;}
        }
        for(auto& r:solver.net){
            r.volume=volume(r);balance-=r.volume;
            if(r.down<0)balance-=r.exit*dt;
        }
        check(std::isfinite(balance),"box volume");
        for(int i=0;i<m;i++){
            auto& r=solver.net[i];int j=0;
            for(auto& x:r.xs){out<<dt*k<<'\t'<<i<<'\t'<<j++<<'\t'<<x.H<<'\t'<<x.Q<<'\t'<<r.exit<<'\t'<<r.volume<<'\t'<<balance;
                if(compound)out<<'\t'<<accepted<<'\t'<<retries<<'\t'<<solver.iterations<<'\t'<<(!x.profile.empty()&&x.H>std::min(x.profile.front().z,x.profile.back().z));
                out<<'\n';
            }
        }
    }
}
