#pragma once
#include "weir213.hpp"
namespace hydro::dynamic {
// SI, signed positive into the channel. Linear forcing is integrated on each
// accepted interval, including any sample times inside an adaptive substep.
struct SideControl {
    int kind{},pool=-1;
    double poolStage{};
    bool coupledWeir=false;
    double invert{},onset{},finalCapacity{};
    // 8 rectangular port (capacity=Cd*width), 9 bed conductance, 10 piping strip.
    int law{},sensor=-1;double weight{};
    double aperture{},pipe{},offset{},strip{},width{},side{},pipeCd{};
    static double port(double a,double b,double sill,double height,double cdWidth){
        double hi=std::max(a,b)-sill,lo=std::max(0.,std::min(a,b)-sill);
        if(hi<=0)return 0;
        double wet=std::min(hi,height),sub=std::min(wet,lo);
        double d=hi-lo;
        double drowned=sub*d/std::sqrt(std::hypot(d,1.e-5));
        auto primitive=[](double x){return x*std::sqrt(x);};
        double freeJet=(2./3)*(primitive(hi-sub)-primitive(hi-wet));
        return std::copysign(cdWidth*std::sqrt(2*g)*(drowned+freeJet),a-b);
    }
    double discharge(double a,double b,double t)const{
        if(law==12)return port(a,b,crest,sample(t),capacity);
        if(law==8)return port(a,b,crest,aperture,capacity);
        if(law==9)return capacity*(std::max(a,crest)-std::max(b,crest));
        double u=std::clamp((t-opened)/duration,0.,1.);
        double w=width*u;
        double diameter=std::min(w,2*(crest-pipe));
        double z=std::max(invert,pipe-diameter/2);
        double original=weir213(a,b,crest,capacity).q;
        double cover=std::clamp((w/2-offset)/strip+.5,0.,1.);
        if(pipe+diameter/2<crest)
            return original+cover*port(a,b,z,pipe+diameter/2-z,pipeCd*strip);
        if(side>0){
            z=std::max(invert,z-(w-diameter)/2);
            cover=std::clamp((w/2+side*u*(crest-z)-offset)/strip+.5,0.,1.);
            z=std::min(crest,z+std::max(0.,offset-w/2)/(side*u));
        }
        return std::lerp(original,weir213(a,b,z,finalCapacity).q,cover);
    }
    WeirResponse response(double stage,double t)const{
        if(law && (law!=10 || (opened>=0 && t>opened))){
            constexpr double e=1e-6;
            auto q=[&](double a,double b){return discharge(a,b,t);};
            double a=poolStage,b=stage;
            return {q(a,b),(q(a+e,b)-q(a-e,b))/(2*e),(q(a,b+e)-q(a,b-e))/(2*e)};
        }
        if(law==10)return weir213(poolStage,stage,crest,capacity);
        if(!duration)return weir213(poolStage,stage,crest,capacity);
        double f=std::clamp((fraction(t)-onset)/(1-onset),0.,1.);
        return weir213(poolStage,stage,std::lerp(crest,invert,f),std::lerp(capacity,finalCapacity,f));
    }
    // Parametric opening. Trigger only on an accepted river stage.
    double trigger{},duration{},opened=-1;
    double fraction(double t)const{
        if(duration==0)return 1;
        if(opened<0)return 0;
        double u=std::clamp((t-opened)/duration,0.,1.);
        return u*u*(3-2*u);
    }
    double crest{},capacity{};
    std::vector<double> at,value,volume;
    size_t segment(double t)const{
        if(t<=0)return 0;
        return (std::min)(at.size()-2,size_t(std::upper_bound(at.begin(),at.end(),t)-at.begin()-1));
    }
    double sample(double t)const{
        auto i=segment(t);
        return std::lerp(value[i],value[i+1],(t-at[i])/(at[i+1]-at[i]));
    }
    double integral(double t)const{
        auto i=segment(t);
        return volume[i]+.5*(t-at[i])*(value[i]+sample(t));
    }
    // External stage at the interval endpoint. Return Q and dQ/dH.
    std::pair<double,double> flux(double h,double t)const{
        double a=std::max(0.,(pool<0?sample(t):poolStage)-crest),b=std::max(0.,h-crest);
        if(coupledWeir){
            auto y=response(h,t);
            return {y.q,y.db};
        }
        if(kind==1){
            double c=capacity*fraction(t);
            return {c*(a*std::sqrt(a)-b*std::sqrt(b)),-1.5*c*std::sqrt(b)};
        }
        // Fully submerged opening with effective Cd*A; no free-jet extrapolation.
        check(a>0&&b>0,"opening requires both stages above crown");
        double diff=a-b,den=std::hypot(diff,1.e-6);
        double c=capacity*std::sqrt(2*g/den);
        return {c*diff,-c*(1-.5*(diff/den)*(diff/den))};
    }
};
}
