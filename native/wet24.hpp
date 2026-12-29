#pragma once
// First order HLL with per-cell surveys and conservative lateral exchange. Volume is the
// conserved unknown; recover depth with a safeguarded scalar solve.
namespace wet24 {
struct Water {double h=0,a=0,t=0,k=0,p=0;};
struct Section {
    FloodProfile shape;
    double cap=0;
    Water eval(double h)const{
        Water x;x.h=std::max(0.,h);
        check(shape.walls||x.h<=cap,"water exceeds survey");
        for(auto& z:shape.zones)z.accumulate(x.h,x.a,x.t,x.k,nullptr,&x.p);
        x.p*=g;return x;
    }
    Water inverse(double a,double guess)const{
        check(std::isfinite(a)&&a>=-1e-11,"negative wet volume");
        if(a<=0)return {};
        double lo=0,hi=shape.walls?std::max(1.,guess):cap;
        while(shape.walls&&eval(hi).a<a){hi*=2;check(hi<1e7,"depth range");}
        auto top=eval(hi);
        check(top.a+1e-10>=a,"wet survey exceeded");
        double h=guess>0&&guess<hi?guess:.5*hi;
        for(int j=0;j<64;++j){
            auto p=eval(h);
            if(std::abs(p.a-a)<1e-13*std::max(1.,a)){p.a=a;return p;}
            if(p.a<a)lo=h;else hi=h;
            double trial=p.t>0?h+(a-p.a)/p.t:lo;
            h=trial>lo&&trial<hi?trial:.5*(hi+lo);
        }
        throw std::runtime_error("depth inversion");
    }
};
struct Node {
    double dx,z,q;Water w;
    double u()const{return w.a>1e-10?q/w.a:0.;}
};
inline double wave(Water w){return w.t>0?std::sqrt(g*w.a/w.t):0.;}
inline Flux edge(const Section& s,const Node& l,const Node& r){
    double z=std::max(l.z,r.z);
    Water a=s.eval(l.w.h+(l.z-z)),b=s.eval(r.w.h+(r.z-z));
    double u=l.u(),v=r.u(),c=wave(a),d=wave(b);
    double low=std::min({0.,u-c,v-(a.a>0?d:2*d)}),high=std::max({0.,u+(b.a>0?c:2*c),v+d});
    double flow=0,force=0;
    if(high>low){
        flow=(high*a.a*u-low*b.a*v+low*high*(b.a-a.a))/(high-low);
        force=(high*(a.a*u*u+a.p)-low*(b.a*v*v+b.p)+low*high*(b.a*v-a.a*u))/(high-low);
    }
    return {flow,force+l.w.p-a.p,force+r.w.p-b.p};
}
inline Flux interfaceFlux(const Section& a,const Section& b,const Node& l,const Node& r){
    // Symmetric quadrature over the two face geometries. Remove each face's
    // resting pressure, then restore cell pressure to balance a horizontal lake.
    auto x=edge(a,l,r),y=edge(b,l,r);
    return {.5*(x.q+y.q),.5*(x.left+y.left),.5*(x.right+y.right)};
}
inline void run(std::ostream& out,int steps,double dt,bool variable=false){
    int n=count(2,10000),budget=0;
    check(1LL*steps*n<=2000000,"wet output budget");
    std::vector<Section> shapes(variable?n:1);
    std::vector<std::vector<Pocket>> sides(n);
    std::vector<Node> cells(n);std::vector<Flux> face(n+1);
    auto shape=[&](int i)->Section&{return shapes[variable?i:0];};
    for(int i=0;i<n;++i){
        auto& sec=shape(i);auto& x=cells[i];
        if(variable||i==0){
            int m=count(2,10000);budget+=m;check(budget<=250000,"survey budget");
            std::vector<hydro::Point> pts;
            for(int j=0;j<m;++j)pts.push_back({number(),number()});
            sec.cap=std::min(pts.front().z,pts.back().z);
            check(std::min_element(pts.begin(),pts.end(),[](auto a,auto b){return a.z<b.z;})->z==0,"relative bed must start at zero");
            sec.shape.walls=count(0,1);
            int nz=count(1,100);for(int j=0;j<nz;++j)sec.shape.zones.push_back({number(),number(),{}});
            sec.shape.bankComponents=variable;sec.shape.build(pts);
        
        }
        x.dx=number();x.z=number();x.q=number();double h=number();x.w=sec.eval(h);
        check(x.dx>0&&h>=0&&(x.w.a>1e-10||x.q==0),"invalid dry state");
        int np=variable?count(0,8):0;
        for(int j=0;j<np;++j){
            Pocket p;p.crest=number();p.coefficient=number();check(p.coefficient>0,"pond coefficient");
            int k=count(2,10000);budget+=k;check(budget<=250000,"pond budget");
            double start=number(),u=start,z=number();p.level=z;
            for(int t=1;t<k;++t){
                double v=number(),w=number();check(v>=u,"pond order");
                p.terrain.add(v-u,z,w);u=v;z=w;p.level=std::min(p.level,z);
            }
            check(u>start&&p.crest>=p.level,"pond geometry");p.terrain.prepare();
            if(x.z+h>p.crest)p.level=std::max(p.level,x.z+h);
            sides[i].push_back(std::move(p));
        }
    }
    auto& s=shape(n-1);
    auto pond=[&](int i){double a=0;for(auto& p:sides[i])a+=p.state(p.level).a;return a;};
    auto volume=[&](){double v=0;for(int i=0;i<n;++i)v+=(cells[i].w.a+pond(i))*cells[i].dx;return v;};
    double tail=number();long long work=0;
    out<<"end_s\treach\tcell\tstage_m\tQ_m3s\tstorage_m3\tbalance_m3\tdepth_m\twet\tpond_m2\tinitial_m3\tnet_m3\tfinal_m3\n";
    for(int k=1;k<=steps;++k){
        double end=number();VolumeLedger ledger;ledger.start=volume();
        for(double t=0;t<dt;){
            double sub=dt-t;
            for(auto& x:cells){
                double speed=std::abs(x.u())+2*wave(x.w);
                if(speed>0)sub=std::min(sub,.4*x.dx/speed);
            }
            auto ghost=cells.back();
            auto high=s.eval(std::max(tail,end)-ghost.z);
            if(wave(high)>0)sub=std::min(sub,.2*ghost.dx/wave(high));
            work+=n;check(work<=20000000&&t+sub>t,"wet CFL budget");
            ghost.w=s.eval(std::lerp(tail,end,(t+.5*sub)/dt)-ghost.z);ghost.q=0;
            face[0]={0,0,cells.front().w.p};
            for(int i=1;i<=n;++i)face[i]=variable&&i<n?interfaceFlux(shape(i-1),shape(i),cells[i-1],cells[i]):edge(s,cells[i-1],i==n?ghost:cells[i]);
            for(int i=0;i<n;++i){
                double drain=sub*(std::max(0.,-face[i].q)+std::max(0.,face[i+1].q));
                double stock=cells[i].w.a*cells[i].dx;
                if(drain>stock){
                    auto scale=[&](Flux& f){double a=stock/drain;f.q*=a;f.left*=a;f.right*=a;};
                    if(face[i].q<0)scale(face[i]);
                    if(face[i+1].q>0)scale(face[i+1]);
                }
            }
            ledger.flux(-face[n].q,sub);
            for(int i=0;i<n;++i){
                auto& x=cells[i];double f=sub/x.dx;
                auto& section=shape(i);
                double area=x.w.a+f*(face[i].q-face[i+1].q);
                if(!sides[i].empty()){
                    double total=area+pond(i);
                    double lo=0,hi=total;
                    if(!section.shape.walls)hi=std::min(hi,section.eval(section.cap).a);
                    auto residual=[&](double a,bool commit){
                        double stage=x.z+section.inverse(a,x.w.h).h,sum=a;
                        for(auto& p:sides[i]){
                            auto y=p.trial(stage,sub);sum+=y.a;if(commit)p.level=y.h;
                        }
                        return sum-total;
                    };
                    check(residual(lo,false)<=1e-9&&residual(hi,false)>=-1e-9,"exchange capacity");
                    for(int j=0;j<48;++j){double mid=.5*(lo+hi);if(residual(mid,false)>0)hi=mid;else lo=mid;}
                    double next=.5*(lo+hi);
                    if(next<area&&area>0)x.q*=next/area;
                    residual(next,true);area=next;
                }
                x.w=section.inverse(area,x.w.h);
                double q=x.q+f*(face[i].right-face[i+1].left);
                x.q=x.w.a>1e-10&&x.w.k>0?q/(1+sub*g*x.w.a*std::abs(q)/(x.w.k*x.w.k)):0;
                check(std::isfinite(x.q),"wet flux");
            }
            t+=sub;
        }
        tail=end;double v=volume();ledger.finish=v;
        for(int i=0;i<n;++i){
            auto& x=cells[i];out<<dt*k<<"\t0\t"<<i<<'\t'<<x.z+x.w.h<<'\t'<<x.q<<'\t'<<v<<'\t'<<ledger.residual()<<'\t'<<x.w.h<<'\t'<<(x.w.a>1e-10)<<'\t'<<pond(i)<<'\t'<<ledger.start<<'\t'<<ledger.net<<'\t'<<ledger.finish<<'\n';
        }
    }
}
}
