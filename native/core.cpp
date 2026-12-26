#include "core.hpp"
#include <cmath>
#include <numeric>
#include <unordered_set>
namespace hydro {
static double checked(double d){
    if(!std::isfinite(d)) throw std::domain_error("non-finite value or overflow");
    return d;
}
Volume integrate(const Flow& q){
    const auto n=q.values.size();
    const bool instant=q.kind==Kind::instant;
    q.validate();
    if(instant&&n<2)throw std::invalid_argument("need two instantaneous samples");
    if(!instant&&!q.offsets.empty())throw std::invalid_argument("mean flows require regular intervals");
    if(!instant&&q.kind!=Kind::mean_start&&q.kind!=Kind::mean_end)throw std::invalid_argument("not a flow rate");
    const double factor=convert(1,q.unit,Unit::cms);
    double sum=0,correction=0,previous=0;
    double dt=std::chrono::duration<double>(q.step).count();
    for(size_t i=0;i<n;i++){
        if(!q.missing.empty()&&q.missing[i]) throw std::domain_error("missing flow");
        const double current=checked(q.values[i])*factor;
        if(instant&&!i){previous=current;continue;}
        if(!q.offsets.empty()){
            auto a=q.offsets[i-1].count(), b=q.offsets[i].count();
            if(b<=a) throw std::domain_error("time order");
            dt=static_cast<double>(uint64_t(b)-uint64_t(a))/1e6;
        }
        const double x=checked((instant?std::midpoint(previous,current):current)*dt);
        const double next=checked(sum+x);
        correction+=std::abs(sum)>=std::abs(x)?(sum-next)+x:(x-next)+sum;
        sum=next;
        previous=current;
    }
    return {checked(sum+correction)};
}
Algorithm flow_volume(){
    return {"hydro.volume/2",[](Inputs args)->Value{
        if(args.size()!=1) throw std::invalid_argument("expected one flow");
        return integrate(std::get<Flow>(*args.front()));
    }};
}
void Graph::source(std::string id,Value v){
    if(id.empty()) throw std::invalid_argument("empty id");
    auto& node=nodes[id];
    if(node.op.run) throw std::invalid_argument("cannot replace operator");
    node.meta={id,"input/1",{},++revision};
    node.cached=std::make_shared<const Value>(std::move(v));
    std::vector<std::string> todo=node.children;
    while(!todo.empty()){
        auto& child=nodes.at(todo.back());
        todo.pop_back();
        if(!child.cached) continue;
        child.cached.reset();
        todo.insert(todo.end(),child.children.begin(),child.children.end());
    }
}
void Graph::add(std::string id,std::vector<std::string> parents,Algorithm op){
    if(id.empty()||nodes.contains(id)||parents.empty()||op.version.empty()||!op.run)
        throw std::invalid_argument("invalid node");
    for(auto& p:parents) if(!nodes.contains(p)) throw std::invalid_argument("missing parent");
    nodes.emplace(id,Node{{id,op.version,parents,0},std::move(op),{},{}});
    for(auto& p:parents) nodes.at(p).children.push_back(id);
}
Ref Graph::get(const std::string& id){
    auto& target=nodes.at(id);
    if(target.cached) return target.cached;
    std::vector<Node*> todo{&target};
    while(!todo.empty()){
        auto& n=*todo.back();
        if(n.cached){todo.pop_back();continue;}
        std::vector<Ref> args;
        for(auto& p:n.meta.parents){
            auto& parent=nodes.at(p);
            if(!parent.cached){todo.push_back(&parent);break;}
            args.push_back(parent.cached);
        }
        if(args.size()!=n.meta.parents.size()) continue;
        n.cached=std::make_shared<const Value>(n.op.run(args));
        n.meta.revision=++revision;
        todo.pop_back();
    }
    return target.cached;
}
std::vector<Trace> Graph::trace(const std::string& id) const{
    std::vector<Trace> result;
    std::unordered_set<std::string> seen;
    std::vector<std::string> todo{id};
    while(!todo.empty()){
        auto key=todo.back();todo.pop_back();
        if(!seen.insert(key).second)continue;
        auto& n=nodes.at(key);
        if(!n.cached)throw std::logic_error("evaluate before trace");
        result.push_back(n.meta);
        todo.insert(todo.end(),n.meta.parents.begin(),n.meta.parents.end());
    }
    return result;
}
}