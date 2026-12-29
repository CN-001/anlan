#pragma once
namespace hydro::dynamic {
// All fluxes are signed positive into the domain. Only accepted substeps
// contribute and internal junction transfers cancel within the domain.
struct VolumeLedger {
    double start=0,net=0,finish=0;
    void flux(double rate,double seconds){net+=rate*seconds;}
    double residual()const{
        double r=start+net-finish;
        check(std::isfinite(r),"nonfinite water budget");return r;
    }
};
}
