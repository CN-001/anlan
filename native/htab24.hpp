#pragma once
// Exactly the stage-polynomial geometry used in the implicit solver. No sampling
// approximation enters the solver. Stage zero is allowed for dry table entries.
static void hydraulicTable(std::ostream& out,int rows,double step,bool banks=false,bool tagged=false){
    int sections=count(1,10000),points=0;
    check(1LL*rows*sections<=1000000,"table size");
    out<<"section\tstage_m\tarea_m2\ttop_m\tperimeter_m\tradius_m\tK\talpha\tbeta\tstorage_m2\tinactive_m2\textended\n";
    for(int id=0;id<sections;++id){
        double base=number();
        int n=count(2,10000);points+=n;check(points<=250000,"point budget");
        std::vector<hydro::Point> pts;
        for(int j=0;j<n;++j)pts.push_back({number(),number()});
        FloodProfile profile;profile.bankComponents=banks;profile.walls=count(0,1);
        int zones=count(1,1000);
        check(1LL*rows*zones<=5000000,"zone budget");
        for(int j=0;j<zones;++j)profile.zones.push_back({number(),number(),{}});
        if(tagged){
            int channel=count(0,zones-1);
            profile.bankComponents=false;
            for(int j=0;j<zones;++j)if(j!=channel){
                auto& z=profile.zones[j];z.separate=true;
                z.wallL=profile.walls&&j==0?pts.front().z:1e100;
                z.wallR=profile.walls&&j==zones-1?pts.back().z:1e100;
            }
        }
        profile.build(pts);
        Lateral side;
        if(count(0,1)){
            side.transition=number();check(side.transition>=0,"activation");
            for(int k=0;k<2;++k)side.limits.push_back({number(),number(),count(0,1)!=0});
            side.prepare(pts,profile,tagged);
        }
        for(int j=0;j<rows;++j){
            double h=base+step*j;
            bool extended=h>std::min(pts.front().z,pts.back().z);
            check(std::isfinite(h)&&(!extended||profile.walls),"beyond surveyed ends");
            double stored=0,w=0,k=0,per=0,m2=0,m3=0;
            for(auto& z:profile.zones){
                double a=0,c=0;z.accumulate(h,a,w,c,&per);
                stored+=a;k+=c;
                if(a>0){m2+=c*c/a;m3+=c*c*c/(a*a);}
            }
            double a=stored;
            if(!side.limits.empty()){
                auto u=side.active(h,profile);
                a=u.a;w=u.t;k=u.k;per=u.p;m2=u.m2;m3=u.m3;
            }
            double alpha=k>0?a*a*m3/(k*k*k):1,beta=k>0?a*m2/(k*k):1;
            check(std::isfinite(alpha+beta+k+a+w+per),"table overflow");
            out<<id+1<<'\t'<<h<<'\t'<<a<<'\t'<<w<<'\t'<<per<<'\t'<<(per>0?a/per:0)<<'\t'<<k<<'\t'<<alpha<<'\t'<<beta<<'\t'<<stored<<'\t'<<std::max(0.,stored-a)<<'\t'<<extended<<'\n';
        }
    }
}
