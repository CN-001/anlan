#pragma once
namespace hydro::dynamic {
struct WeirResponse {
    double q,da,db;
};
// Positive from a to b. Differentiate on both sides of flow reversal.
// Use free flow until tailwater exceeds critical depth, then drowned flow.
inline WeirResponse weir213(double a,double b,double crest,double c){
    double l=std::max(0.,a-crest),r=std::max(0.,b-crest);
    double d=l-r,h=std::min(l,r);
    if(h<=2*std::max(l,r)/3){
        double k=c*std::sqrt(std::max(l,r));
        return {d>0?k*l:-k*r,d>0?1.5*k:0,d<0?-1.5*k:0};
    }
    double w=std::hypot(d,1e-5),k=c*std::sqrt(6.75/w);
    double slope=k*h*(1-.5*(d/w)*(d/w));
    return {k*h*d,slope+k*std::min(d,0.),-slope+k*std::max(d,0.)};
}
}
