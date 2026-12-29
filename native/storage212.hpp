#pragma once
// Volume unknowns keep internal transfers antisymmetric even across curve knots.
struct StorageLink {
    int a,b;
    std::vector<std::pair<double,double>> crest;
    double flow=0;
};
static bool correctStorage(std::vector<LevelPool>& pools,std::vector<StorageLink>& edges,double dt,bool drowned){
    int n=int(pools.size());
    std::vector<double> rhs(n),z(n),dh(n);
    std::vector<std::vector<double>> J(n,std::vector<double>(n));
    for(int i=0;i<n;++i){
        auto& p=pools[i];
        z[i]=p.stage(p.trial);
        size_t j=std::min(p.v.size()-1,size_t(std::upper_bound(p.v.begin(),p.v.end(),p.trial)-p.v.begin()));
        dh[i]=(p.h[j]-p.h[j-1])/(p.v[j]-p.v[j-1]);
        p.exchange=0;J[i][i]=1;
        for(auto [x,c]:p.links){
            p.exchange+=c->flux(x->H,x->clock).first;
            if(c->coupledWeir)J[i][i]+=dt*dh[i]*c->response(x->H,x->clock).da;
            else if(c->kind==1)J[i][i]+=dt*dh[i]*1.5*c->fraction(x->clock)*c->capacity*std::sqrt(std::max(0.,z[i]-c->crest));
            else J[i][i]-=dt*dh[i]*c->flux(x->H,x->clock).second;
        }
        rhs[i]=p.volume-p.trial+dt*(p.inflow-p.exchange);
    }
    for(auto& e:edges){
        int a=e.a,b=e.b;
        double qa=0,qb=0;
        e.flow=0;
        for(auto [s,c]:e.crest){
            double l=std::max(0.,z[a]-s),r=std::max(0.,z[b]-s);
            if(drowned){
                auto y=weir213(z[a],z[b],s,c);
                e.flow+=y.q;qa+=y.da;qb-=y.db;
                continue;
            }
            double u=c*std::sqrt(l),v=c*std::sqrt(r);
            e.flow+=u*l-v*r;qa+=1.5*u;qb+=1.5*v;
        }
        rhs[a]-=dt*e.flow;rhs[b]+=dt*e.flow;
        double x=dt*qa*dh[a],y=dt*qb*dh[b];
        J[a][a]+=x;J[b][a]-=x;J[b][b]+=y;J[a][b]-=y;
    }
    double norm=0;
    for(double r:rhs){check(std::isfinite(r),"pool residual");norm=std::max(norm,std::abs(r));}
    if(norm<1e-7)return true;
    // Positive diagonal, nonpositive off-diagonals and strict column dominance.
    for(int i=0;i<n;++i){
        check(J[i][i]>0,"storage pivot");
        for(int j=i+1;j<n;++j)if(J[j][i]){
            double f=J[j][i]/J[i][i];
            for(int k=i+1;k<n;++k)J[j][k]-=f*J[i][k];
            rhs[j]-=f*rhs[i];
        }
    }
    for(int i=n-1;i>=0;--i){
        for(int j=i+1;j<n;++j)rhs[i]-=J[i][j]*rhs[j];
        rhs[i]/=J[i][i];
        pools[i].trial+=rhs[i];
    }
    return false;
}
