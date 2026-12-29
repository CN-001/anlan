#include <numeric>
#pragma once
#include "box.hpp"
#include "pool211.hpp"
#include "storage212.hpp"
static void boxRun(std::ostream& out,int steps,double dt,bool mean,bool weighted,bool compound,bool split=false,bool exchange=false,bool lateral=false,bool balanced=false,bool banks=false,bool parallelPaths=false,bool smooth=false,bool initialize=false,bool controls=false,bool loss=false,bool coupled=false,bool weightedLoss=false,bool network=false,bool energy=false,bool drowned=false,bool sharedHead=false,bool commonBeta=false,bool culverts=false,bool arithmetic=false,bool harmonic=false){
    int m=count(1,1000),parts=count(1,100000);
    Box solver;solver.harmonic=harmonic;solver.arithmetic=arithmetic;solver.commonBeta=commonBeta;solver.sharedHead=sharedHead;solver.energy=energy;solver.localLoss=loss;solver.weightedLoss=weightedLoss;solver.parallelPaths=parallelPaths;solver.balanced=balanced;solver.exchange=exchange;solver.areaWeighted=weighted;solver.adaptive=compound;
    solver.limit=number();solver.power=number();solver.transition=number();
    check(solver.transition>0&&solver.limit>=0&&solver.power>=1&&solver.power<=128,"LPI parameters");
    if(exchange){count(23,23);solver.geometric=count(0,1)!=0;}
    if(split){solver.split=true;solver.partition=count(0,1)!=0;}
    double interval=banks?number():0;check(!banks||interval>0,"bank table step");
    int total=0,points=0;
    for(int i=0;i<m;i++){
        Branch r;
        r.down=count(-1,m-1);
        check(r.down<0||r.down>i,"expected downstream order");
        int n=count(2,100000);
        total+=n;
        check(1LL*total*steps<=2000000&&1LL*total*steps*parts<=100000000,"box budget");
        for(int j=0;j<n;j++){
            XS x{};x.activeMomentum=balanced;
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
                x.flood.tableStep=interval;x.flood.bankComponents=banks;x.flood.build(x.profile);
            }
            if(exchange){
                check(!x.flood.zones.empty(),"expected compound geometry");
                if(solver.geometric){
                    x.firstZone=count(0,2);
                    check(x.firstZone+x.flood.zones.size()<=3,"water zones");
                    double l=number(),d=number();
                    if(x.dx>0){
                        check(l>0&&d>0,"invalid lateral lengths");
                        x.lengths={l/x.dx,d/x.dx};
                    }else check(l==0&&d==0,"terminal lengths");
                }
                auto& side=x.side;
                int masks=count(0,1);
                if(masks){
                    side.transition=number();check(side.transition>=0,"transition width");
                    for(int k=0;k<2;++k)side.limits.push_back({number(),number(),count(0,1)!=0});
                    side.prepare(x.profile,x.flood);
                }
                int np=count(0,8);
                for(int k=0;k<np;++k){
                    Pocket pond;pond.crest=number();pond.coefficient=number();
                    check(pond.coefficient>0,"exchange coefficient");
                    int npts=count(2,10000);points+=npts;check(points<=250000,"pocket budget");
                    double first=number(),last=first,z=number();pond.level=z;
                    for(int t=1;t<npts;++t){
                        double u=number(),v=number();check(u>=last,"pocket station");
                        pond.terrain.add(u-last,z,v);last=u;z=v;pond.level=std::min(z,pond.level);
                    }
                    check(last>first,"pocket width");
                    pond.terrain.prepare();
                    pond.floor=pond.level;
                    if(x.H>pond.crest)pond.level=std::max(pond.level,x.H);
                    side.ponds.push_back(std::move(pond));
                }
            }
            if(split){
                check(x.flood.zones.size()==3,"three hydraulic zones required");
                double l=number(),d=number();
                if(x.dx>0){
                    check(l>0&&d>0,"invalid floodplain length");
                    x.lengths={l/x.dx,d/x.dx};
                }else check(l==0&&d==0,"terminal lengths");
            }
            if(initialize)check(!x.profile.empty(),"initialization requires surveyed profile");
            if(smooth)x.momentumStep=interval;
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
    std::vector<LevelPool> pools;
    int remaining=2000000;
    if(coupled){
        for(auto& r:solver.net){
            r.slope=number();
            check(r.slope>=0&&(!r.slope||(r.down<0&&r.rating.nodes.empty())),"tail slope conflict");
        }
        if(count(0,1)){
            for(auto& r:solver.net){
                double slope=number();
                check(slope>0,"initial slope");
                for(auto& x:r.xs){
                    double lo=x.z+1e-4,hi=x.flood.walls?x.z+100:std::min(x.profile.front().z,x.profile.back().z);
                    auto capacity=[&](double h){return x.at(h,0).K*std::sqrt(slope);};
                    check(x.Q>0&&capacity(hi)>=x.Q,"initial normal depth bracket");
                    for(int j=0;j<55;++j){
                        double mid=.5*(lo+hi);
                        if(capacity(mid)>x.Q)hi=mid;else lo=mid;
                    }
                    x.H=(lo+hi)*.5;
                    check(std::abs(capacity(x.H)-x.Q)<1e-6,"initial normal depth residual");
                    for(auto& p:x.side.ponds)p.level=x.H>p.crest?std::max(x.H,p.floor):p.floor;
                }
            }
        }
        pools.resize(count(1,128));
        for(auto& p:pools){
            p.volume=number();
            for(int n=count(2,10000);n;--n){
                double h=number(),vol=number();
                check(vol>=0&&(p.v.empty()||(h>p.h.back()&&vol>p.v.back())),"invalid pool curve");
                p.h.push_back(h);p.v.push_back(vol);
            }
            p.stage(p.volume);series211(p.forcing,remaining,steps*dt);
        }
    }
    std::vector<StorageLink> edges;
    if(network){
        int budget=100000;
        for(int k=count(0,1024);k;--k){
            StorageLink e;
            e.a=count(0,int(pools.size())-1);e.b=count(0,int(pools.size())-1);
            check(e.a!=e.b,"self connection");
            int n=count(1,budget);budget-=n;
            for(int j=0;j<n;++j){
                double z=number(),c=number();check(c>0,"weir capacity");
                check(z>=std::min(pools[e.a].h.front(),pools[e.b].h.front()),"crest below both storage curves");
                e.crest.emplace_back(z,c);
            }
            edges.push_back(std::move(e));
        }
    }
    if(controls){
        for(int n=count(0,10000);n>0;--n){
            auto& branch=solver.net[count(0,m-1)];
            auto& xs=branch.xs[count(0,int(branch.xs.size())-2)];
            SideControl item;
            item.kind=count(0,network?12:coupled?4:2);item.crest=number();item.capacity=number();
            check(!item.kind||item.capacity>0,"structure coefficient");
            if(item.kind>=3){
                item.kind-=2;item.pool=count(0,int(pools.size())-1);
                if(item.kind>=4){
                    item.coupledWeir=true;
                    if(item.kind>=6){
                        item.law=item.kind+2;
                        if(item.law==12){
                            for(int k=count(2,10000);k>0;--k){
                                double time=number(),height=number();
                                check((item.at.empty()?time==0:time>item.at.back())&&height>=0,"gate schedule");
                                item.at.push_back(time);item.value.push_back(height);
                            }
                            check(item.at.back()>=steps*dt,"gate schedule coverage");
                        }else if(item.law==8){
                            item.aperture=number();check(item.aperture>0,"port height");
                        }else if(item.law==10||item.law==11){
                            item.trigger=number();item.duration=number();item.invert=number();
                            item.pipe=number();item.offset=number();item.strip=number();
                            item.width=number();item.side=number();item.pipeCd=number();item.finalCapacity=number();
                            check(item.duration>0&&item.invert<item.pipe&&item.pipe<item.crest&&item.strip>0&&item.width>0&&item.side>=0&&item.offset>=0&&item.pipeCd>0&&item.finalCapacity>0,"piping profile");
                            if(item.law==11){
                                item.law=10;item.sensor=count(0,int(branch.xs.size())-2);item.weight=number();
                                check(item.weight>=0&&item.weight<=1,"sensor fraction");
                                auto& xs0=branch.xs;
                                if(std::lerp(xs0[item.sensor].H,xs0[item.sensor+1].H,item.weight)>=item.trigger)item.opened=0;
                            }else if(xs.H>=item.trigger)item.opened=0;
                        }
                    }else if(item.kind==5){
                        item.trigger=number();item.duration=number();item.invert=number();
                        item.onset=number();item.finalCapacity=number();
                        check(item.duration>0&&item.invert<item.crest&&item.onset>=0&&item.onset<1&&item.finalCapacity>0,"breach profile");
                        if(xs.H>=item.trigger)item.opened=0;
                    }
                    item.kind=1;
                }else if(item.kind==3){
                    item.kind=1;item.trigger=number();item.duration=number();
                    check(item.duration>0&&item.trigger>item.crest,"opening trigger or duration");
                    if(xs.H>=item.trigger)item.opened=0;
                }
            }else series211(item,remaining,steps*dt);
            xs.controls.push_back(std::move(item));
        }
    }
    for(auto& r:solver.net)for(auto& x:r.xs)for(auto& c:x.controls)
        if(c.pool>=0)pools[c.pool].links.push_back({&x,&c});
    if(culverts)for(int n=count(1,10000);n>0;--n){
        auto& xs=solver.net[count(0,m-1)].xs;
        auto& b=xs[count(0,int(xs.size())-2)].barrel;
        check(!b.barrels,"duplicate culvert");
        b.barrels=count(1,1000);b.width=number();b.height=number();b.length=number();
        b.rough=number();b.loss=number();b.up=number();b.down=number();b.deck=number();b.weir=number();check(b.weir>=0,"roadway weir");
        check(b.width>0&&b.height>0&&b.length>0&&b.rough>0&&b.loss>0,"culvert parameters");
    }
    auto volume=[exchange](const Branch& r){
        double v=0,a=0;
        for(size_t j=0;j<r.xs.size();++j){
            auto& x=r.xs[j];auto prop=x.at(x.H,x.Q);double b=exchange?prop.stored+x.pondArea():prop.A;
            if(j){
                auto& prev=r.xs[j-1];auto f=prev.lengths;
                if(f.left==1&&f.right==1)v+=(a+b)*.5*prev.dx;
                else v+=(prev.storage(prev.H,f).a+x.storage(x.H,f).a+prev.pondArea()+x.pondArea())*.5*prev.dx;
            }
            a=b;
        }
        return v;
    };
    std::vector<double> q(m),z(m),u(m),v(m);
    std::vector<double> side,prior;
    if(lateral)side.resize(total-m);
    auto read=[&](){
        for(int i=0;i<m;i++){q[i]=number();z[i]=number();}
        prior=side;
        for(double& flow:side){flow=number();check(flow>=0,"negative lateral inflow");}
    };
    read();
    if(initialize){
        // Solve the stationary form of this same discrete momentum equation.
        auto flows=q;
        for(size_t i=0;i<solver.net.size();++i){
            auto& r=solver.net[i];
            check(flows[i]>=0&&r.rating.nodes.empty(),"steady initialization needs forward flow and tail stage");
            for(auto& x:r.xs){
                x.Q=x.oldQ=flows[i];
                for(auto& c:x.controls){
                    check(!c.kind,"stage-controlled structures require explicit initial stage");
                    flows[i]+=c.sample(0);
                }
                check(flows[i]>=0,"initial withdrawal exceeds forward inflow");
            }
            if(r.down>=0)flows[r.down]+=flows[i];
        }
        for(size_t i=solver.net.size();i-->0;){
            auto& r=solver.net[i];
            auto& end=r.xs.back();
            end.H=r.down<0?z[i]:solver.net[r.down].xs.front().H;
            if(end.H<=end.z+1e-6||end.at(end.H,end.Q).fr>=1)
                throw std::runtime_error("dry or critical junction/tail: reach="+std::to_string(i+1));
            for(size_t j=r.xs.size()-1;j-->0;){
                auto& a=r.xs[j];auto& b=r.xs[j+1];
                auto right=b.at(b.H,b.Q);
                double top=std::min(a.profile.front().z,a.profile.back().z);
                double bottom=a.z+2e-6;
                auto residualAt=[&](double h){
                    auto left=a.at(h,a.Q);
                    return solver.momentum(a,b,left,right,b.H-h,a.Q+b.Q,1.);
                };
                if(a.flood.walls){
                    top=std::max({top,b.H+1.,bottom+1.});
                    for(int h=0;h<12 && residualAt(top)>0;++h)top+=std::ldexp(1.,h);
                }
                if(!(top>bottom))throw std::runtime_error("no wet channel at surveyed ends");
                if(a.Q==0&&b.Q==0&&b.H>=bottom&&b.H<=top){a.H=b.H;continue;}
                // Search from the deep branch and isolate the first admissible root.
                bool found=false;
                double hi=top,fh=residualAt(hi);
                for(int n=1;n<=256;++n){
                    double t=1.-n/256.;
                    double lo=bottom+(top-bottom)*t*t;
                    double fl=residualAt(lo);
                    if(fl>=0&&fh<=0){
                        double lower=lo,upper=hi;
                        for(int k=0;k<60;++k){
                            double mid=std::midpoint(lower,upper);
                            if(residualAt(mid)>0)lower=mid;else upper=mid;
                        }
                        double h=std::midpoint(lower,upper);
                        if(a.at(h,a.Q).fr<1&&std::abs(residualAt(h))<1e-6){
                            a.H=h;found=true;break;
                        }
                    }
                    if(fh>0&&fl>0&&a.at(lo,a.Q).fr>=1)break;
                    hi=lo;fh=fl;
                }
                if(!found)throw std::runtime_error("no surveyed subcritical initial profile: reach="+std::to_string(i+1)+" section="+std::to_string(j+1));
            }
        }
    }
    if(initialize&&exchange){
        for(auto& branch:solver.net)for(auto& x:branch.xs)
            for(auto& pond:x.side.ponds)pond.level=x.H>pond.crest?std::max(x.H,pond.floor):pond.floor;
    }
    std::vector<SideControl*> breaches;
    for(auto& p:pools)for(auto [x,c]:p.links)if(c->duration&&c->coupledWeir)breaches.push_back(c);
    out<<"end_s\treach\tcell\tstage_m\tQ_m3s\tout_mean_m3s\tstorage_m3\tbalance_m3";
    if(compound)out<<"\tsubsteps\tretries\titerations\textended";
    if(exchange)out<<"\tactive_m2\tineffective_m2\tpond_m2";
    if(parallelPaths)out<<"\tinitial_m3\tnet_m3\tfinal_m3";
    for(size_t i=0;i<pools.size();++i)out<<"\tpool"<<i<<"_m\tpool"<<i<<"_m3";
    if(!breaches.empty())out<<"\tfirst_breach_s";
    for(size_t i=0;i<edges.size();++i)out<<"\tlink"<<i<<"_m3s";
    out<<"\n";
    for(int k=1;k<=steps;++k){
        auto prev=q,tail=z;read();
        VolumeLedger ledger;
        for(auto& r:solver.net){ledger.start+=volume(r);r.exit=0;}
        for(auto& p:pools)ledger.start+=p.volume;
        int retries=0,accepted=0;solver.iterations=0;
        std::vector<State> rollback;
        if(compound)rollback.reserve(total);
        auto advance=[&](auto&& self,double begin,double end,int depth)->void{
            double seconds=dt*(end-begin);
            for(int i=0;i<m;++i){
                u[i]=mean?q[i]:std::lerp(prev[i],q[i],end);
                v[i]=std::lerp(tail[i],z[i],end);
            }
            double sideQ=0;
            if(lateral){
                size_t idx=0;
                for(auto& reach:solver.net)for(auto& x:reach.xs)if(x.dx>0){
                    x.lateral=std::lerp(prior[idx],side[idx],end);
                    ++idx;sideQ+=x.lateral;
                }
            }
            if(controls){
                double start=(k-1+begin)*dt,finish=(k-1+end)*dt;
                for(auto& reach:solver.net)for(auto& x:reach.xs)if(!x.controls.empty()){
                    x.lateral=0;x.clock=finish;
                    for(auto& c:x.controls)if(!c.kind)x.lateral+=(c.integral(finish)-c.integral(start))/seconds;
                }
            }
            if(compound){
                rollback.clear();
                for(auto& r:solver.net)for(auto& x:r.xs)rollback.push_back({x.H,x.Q});
            }
            auto restore=[&](){
                size_t j=0;
                for(auto& r:solver.net)for(auto& x:r.xs){
                    x.H=rollback[j].h;x.Q=rollback[j++].q;
                }
            };
            try{
                for(auto& p:pools)p.begin((k-1+begin)*dt,(k-1+end)*dt);
                for(int it=0;;++it){
                    check(it<24,"pool iteration failed");
                    if(it)restore();
                    for(auto& p:pools)p.apply();
                    solver.step(seconds,u,v,!coupled);
                    bool done=true;
                    if(network)done=correctStorage(pools,edges,seconds,drowned);
                    else for(auto& p:pools)done=p.correct(seconds)&&done;
                    if(done)break;
                }
                if(coupled)for(auto& r:solver.net)for(auto& x:r.xs)
                    for(auto& p:x.side.ponds)p.level=p.trial(x.H,seconds).h;
            }
            catch(const std::runtime_error&){
                if(!compound||depth>=7||++retries>1024)throw;
                size_t j=0;
                for(auto& r:solver.net)for(auto& x:r.xs){
                    x.H=rollback[j].h;x.Q=rollback[j++].q;
                }
                double mid=(begin+end)*.5;
                self(self,begin,mid,depth+1);self(self,mid,end,depth+1);return;
            }
            if(controls)for(auto& reach:solver.net)for(auto& x:reach.xs)
                if(!x.controls.empty())sideQ+=x.external().first;
            if(!breaches.empty())for(auto& reach:solver.net)for(auto& x:reach.xs)for(auto& c:x.controls)
                if(c.sensor>=0&&c.opened<0){
                    auto& left=reach.xs[c.sensor];auto& right=reach.xs[c.sensor+1];
                    if(std::lerp(left.H,right.H,c.weight)>=c.trigger)c.opened=x.clock;
                }
            for(auto& p:pools){
                for(auto [x,c]:p.links)if(c->sensor<0&&c->duration&&c->opened<0&&x->H>=c->trigger)c->opened=x->clock;
                p.volume=p.trial;sideQ+=p.inflow-p.exchange;
            }
            ++accepted;ledger.flux(sideQ,seconds);
            for(auto in:u)ledger.flux(in,seconds);
            for(auto& r:solver.net)r.exit+=r.xs.back().Q*seconds/dt;
        };
        for(int j=1;j<=parts;++j){
            try{advance(advance,double(j-1)/parts,double(j)/parts,0);}
            catch(...){std::cerr<<k<<" "<<j<<" ";throw;}
        }
        for(auto& r:solver.net){
            r.volume=volume(r);ledger.finish+=r.volume;
            if(r.down<0)ledger.flux(-r.exit,dt);
        }
        for(auto& p:pools)ledger.finish+=p.volume;
        double balance=ledger.residual();
        double firstBreach=-1;
        for(auto c:breaches)if(c->opened>=0&&(firstBreach<0||c->opened<firstBreach))firstBreach=c->opened;
        for(int i=0;i<m;i++){
            auto& r=solver.net[i];int j=0;
            for(auto& x:r.xs){out<<dt*k<<'\t'<<i<<'\t'<<j++<<'\t'<<x.H<<'\t'<<x.Q<<'\t'<<r.exit<<'\t'<<r.volume<<'\t'<<balance;
                if(compound)out<<'\t'<<accepted<<'\t'<<retries<<'\t'<<solver.iterations<<'\t'<<(!x.profile.empty()&&x.H>std::min(x.profile.front().z,x.profile.back().z));
                if(exchange){auto p=x.at(x.H,x.Q);out<<'\t'<<p.A<<'\t'<<p.stored-p.A<<'\t'<<x.pondArea();}
                if(parallelPaths)out<<'\t'<<ledger.start<<'\t'<<ledger.net<<'\t'<<ledger.finish;
                for(auto& p:pools)out<<'\t'<<p.stage(p.volume)<<'\t'<<p.volume;
                if(!breaches.empty())out<<'\t'<<firstBreach;
                for(auto& e:edges)out<<'\t'<<e.flow;
                out<<'\n';
            }
        }
    }
}
