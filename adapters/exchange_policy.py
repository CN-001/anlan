"""Conservative export preflight. Evidence is scoped to a specific workflow."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Profile:
    target:str
    version:str
    route:str
    supported:frozenset
    native_verified:bool=False

PROFILES=(
    Profile('ArcGIS Desktop','10.8','new-json',frozenset({'polyline-4326','text','null'}),True),
    Profile('HEC-RAS','unverified','patch',frozenset()),
    Profile('HEC-RAS','unverified','new',frozenset()),
    Profile('HEC-HMS','unverified','patch',frozenset()),
    Profile('HEC-HMS','unverified','new',frozenset()),
)
def preflight(target,version,route,objects):
    profile=next((p for p in PROFILES if (p.target,p.version,p.route)==(target,version,route)),None)
    if not objects or not profile or not profile.supported:return {'state':'blocked','reason':'unsupported scope'}
    blocked=[name for name,features in objects.items() if not features or not set(features)<=profile.supported]
    return dict(state='blocked' if blocked else 'eligible_for_validation',blocked=blocked,
                reference_verified=profile.native_verified,output_verified=False)
