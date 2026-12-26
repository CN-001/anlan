#include "steady.hpp"
#include <cmath>
#include <algorithm>
#include <numeric>
#include <set>
#include <deque>
namespace hydro {
using namespace std;
static void check(bool ok,const char* message){if(!ok)throw domain_error(message);}
static Surface state(const Cross& c,double q,double z){
    auto h=c.channel.at(z);
    check(h.area>0&&h.K>0&&h.width>0,"dry or zero conveyance");
    Surface s;s.q=q;s.z=z;s.velocity=q/h.area;
    s.fr=q/critical_capacity(h);
    s.sf=pow(q/h.K,2);
    for(size_t i=0;i<3;i++){
        s.shares[i]=h.zones[i]/h.K;
        if(h.areas[i]>0)s.alpha+=s.shares[i]*pow(s.shares[i]*h.area/h.areas[i],2);
    }
    s.energy=z+s.alpha*pow(s.velocity,2)/(2*9.80665);
    check(isfinite(s.energy+s.fr+s.sf),"invalid hydraulic state");
    return s;
}
static Surface start(const Cross& c,double q,Boundary boundary){
    double z=boundary.value;
    if(boundary.mode!=Boundary::known){
        auto candidates=c.channel.solve(q,z,boundary.mode==Boundary::critical);
        check(candidates.size()==1,"nonunique or absent boundary depth");
        z=candidates.front().stage;
    }
    auto s=state(c,q,z);
    check(s.fr<=1+1e-8,"supercritical outlet");
    s.control=boundary.mode==Boundary::known?"stage":boundary.mode==Boundary::normal?"normal":"critical";
    return s;
}
static Surface upstream(const Cross& c,double q,const Surface& down,double junctionLength){
    bool junction=junctionLength>0;
    auto eval=[&](double z){
        auto s=state(c,q,z);
        if(junction)s.length=junctionLength;
        else for(size_t i=0;i<3;i++)
            s.length+=c.length[i]*(s.q*s.shares[i]+down.q*down.shares[i])/(s.q+down.q);
        check(s.length>0&&isfinite(s.length),"invalid reach length");
        double k1=s.q/sqrt(s.sf),k2=down.q/sqrt(down.sf);
        s.friction=s.length*pow((s.q+down.q)/(k1+k2),2);
        auto delta=down.energy-down.z-(s.energy-s.z);
        s.local=abs(delta)*(delta>0?c.contraction:c.expansion);
        s.residual=s.energy-down.energy-s.friction-s.local;
        check(isfinite(s.residual),"invalid step");
        s.control=junction?"junction":"step";
        return s;
    };
    auto roots=c.channel.solve(q,0,true);
    check(roots.size()==1,"ambiguous or absent critical control");
    double low=roots[0].stage,high=c.channel.limit;
    auto hi=eval(high);
    check(hi.residual>=-1e-8,"stage above surveyed bank");
    if(abs(hi.residual)<=1e-8)return hi;
    // Isolate the upper branch without bisecting across shelf discontinuities.
    auto& levels=c.channel.breakpoints();
    for(size_t i=levels.size()-1;i>0&&levels[i]>low;--i){
        double top=levels[i],bottom=max(low,levels[i-1]);
        hi=eval(top);
        if(abs(hi.residual)<=1e-8&&hi.fr<1)return hi;
        for(int j=1;j<=16;++j){
        double z=j==16?nextafter(bottom,top):lerp(top,bottom,j/16.);
        auto lo=eval(z);
        if(lo.residual<=0&&hi.residual>=0){
            for(int it=1;it<=100;it++){
                double h=midpoint(lo.z,hi.z);
                if(it%2==1&&hi.residual>lo.residual){
                    double fraction=-lo.residual/(hi.residual-lo.residual);
                    if(fraction>.1&&fraction<.9)h=lerp(lo.z,hi.z,fraction);
                }
                auto s=eval(h);
                if(abs(s.residual)<=1e-8){
                    check(s.fr<1,"not subcritical");
                    s.iterations=it;return s;
                }
                if(s.residual<0)lo=s;else hi=s;
            }
            throw domain_error("energy step failed to converge");
        }
        hi=lo;
        }
    }
    throw domain_error("no bracketed subcritical step");
}
Profile steady(const Network& net,const Scenario& scenario){
    check(!net.reaches.empty(),"empty network");
    map<ReachId,vector<double>> flows;
    map<ReachId,vector<ReachId>> parents;
    deque<ReachId> queue;
    for(auto& [id,reach]:net.reaches){
        check(!reach.empty()&&scenario.flow.contains(id),"missing flow profile");
        auto& changes=scenario.flow.at(id);
        double q=0;size_t used=0;
        set<string> seen;
        for(auto& c:reach){
            check(seen.insert(c.station).second,"duplicate station");
            if(changes.contains(c.station)){q=changes.at(c.station);++used;}
            check(q>0&&isfinite(q),"missing or invalid flow at reach head");
            flows[id].push_back(q);
        }
        check(used==changes.size(),"unknown station");
        if(net.links.contains(id)){
            auto& link=net.links.at(id);
            check(net.reaches.contains(link.downstream)&&link.distance>0&&!scenario.boundaries.contains(id),"invalid downstream connection");
            parents[link.downstream].push_back(id);
        }else{
            check(scenario.boundaries.contains(id),"missing outlet boundary");
            queue.push_back(id);
        }
    }
    check(flows.size()==scenario.flow.size()&&queue.size()==scenario.boundaries.size()&&net.links.size()+queue.size()==flows.size(),"unknown reach");
    Profile result;
    while(!queue.empty()){
        auto id=queue.front();queue.pop_front();
        const auto& reach=net.reaches.at(id);
        auto& qs=flows.at(id);auto& rows=result[id];rows.resize(qs.size());
        if(net.links.contains(id)){
            auto& link=net.links.at(id);
            rows.back()=upstream(reach.back(),qs.back(),result.at(link.downstream).front(),link.distance);
        }else rows.back()=start(reach.back(),qs.back(),scenario.boundaries.at(id));
        for(size_t i=qs.size()-1;i>0;--i)rows[i-1]=upstream(reach[i-1],qs[i-1],rows[i],0);
        if(parents.contains(id)){
            double sum=0;
            for(auto& p:parents.at(id)){sum+=flows.at(p).back();queue.push_back(p);}
            check(abs(sum-qs.front())<=1e-8*qs.front(),"junction flow mismatch");
        }
    }
    check(result.size()==flows.size(),"cycle in network");
    return result;
}
}
