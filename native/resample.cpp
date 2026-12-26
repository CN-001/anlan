#include "core.hpp"
#include <algorithm>
#include <cmath>
#include <numeric>
namespace hydro {
TimeSeries resample(const TimeSeries& src,Tick target){
    src.validate();
    if(target.count()<=0||!src.offsets.empty())throw std::invalid_argument("regular positive step required");
    if(target==src.step)return src;
    if(!src.notes.empty()||std::any_of(src.quality.begin(),src.quality.end(),[](int x){return x!=0;}))
        throw std::invalid_argument("quality or notes require an explicit aggregation policy");
    TimeSeries r;
    r.step=target;r.origin=src.origin;r.local_origin=src.local_origin;r.zone=src.zone;r.kind=src.kind;r.unit=src.unit;
    auto gap=[&](size_t i){return !src.missing.empty()&&src.missing[i];};
    auto append=[&](double v,bool missing){
        r.values.push_back(missing?0:v);r.missing.push_back(missing);
    };
    size_t n=src.values.size();
    if(target<src.step){
        if(src.kind!=Kind::instant||src.step%target!=Tick::zero())
            throw std::invalid_argument("only integral instantaneous refinement");
        auto factor=size_t(src.step/target);
        if(n-1>999999/factor)throw std::invalid_argument("refinement over one million samples");
        for(size_t i=0;i+1<n;i++){
            append(src.values[i],gap(i));
            for(size_t j=1;j<factor;j++){
                bool missing=gap(i)||gap(i+1);
                append(missing?0:std::lerp(src.values[i],src.values[i+1],double(j)/double(factor)),missing);
            }
        }
        append(src.values.back(),gap(n-1));
    }else{
        bool instant=src.kind==Kind::instant;
        auto factor=size_t(target/src.step);
        size_t count=n-size_t(instant);
        if(target%src.step!=Tick::zero()||!count||count%factor||src.kind==Kind::cumulative)
            throw std::invalid_argument("incomplete group, incompatible step or cumulative reading");
        if(instant)r.kind=Kind::mean_end;
        auto shift=instant?target:(src.kind==Kind::mean_start?Tick{}:target-src.step);
        auto advance=[&](auto& t){
            if(t){
                if(t->time_since_epoch()>Tick::max()-shift)throw std::overflow_error("resampling origin");
                *t+=shift;
            }
        };
        advance(r.origin);advance(r.local_origin);
        for(size_t i=0;i<count;i+=factor){
            double sum=0,correction=0;bool missing=false;
            for(size_t j=i;j<i+factor;j++){
                if(gap(j)||(instant&&gap(j+1))){missing=true;break;}
                double value=instant?std::midpoint(src.values[j],src.values[j+1]):src.values[j];
                if(src.kind!=Kind::period_total)value/=double(factor);
                double next=sum+value;
                correction+=std::abs(sum)>=std::abs(value)?(sum-next)+value:(value-next)+sum;
                sum=next;
            }
            append(sum+correction,missing);
        }
    }
    r.validate();return r;
}
}
