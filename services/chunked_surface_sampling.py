"""Signed distances on structured query blocks without a consolidated surface."""

import numpy as np

from services.model_mesh_parts import iter_model_mesh_parts


def sample_chunked_surface(model,axes,target=250_000):
    import pyvista as pv

    shape=tuple(len(axis) for axis in axes)
    xyz=np.broadcast_arrays(*np.meshgrid(*axes,indexing="ij",sparse=True))
    points=np.column_stack([coordinate.ravel() for coordinate in xyz])
    distance=np.full(shape,np.inf,np.float64)
    crossings=np.zeros((shape[0]*shape[1],shape[2]+1),np.int64)
    gx,gy=np.meshgrid(axes[0],axes[1],indexing="ij")
    xy=np.column_stack((gx.ravel(),gy.ravel()))
    for part in iter_model_mesh_parts(model):
        if not len(part.faces):
            continue
        surface=pv.PolyData.from_regular_faces(np.asarray(part.vertices),np.asarray(part.faces),deep=False)
        sampled=pv.PolyData(points).compute_implicit_distance(surface)
        np.minimum(distance,np.abs(np.asarray(sampled["implicit_distance"]).reshape(shape)),out=distance)
        triangles=np.asarray(part.vertices[part.faces],np.float64)
        # Ignore vertical projections and projections missing this XY block.
        lower=triangles[:,:,:2].min(axis=1)
        upper=triangles[:,:,:2].max(axis=1)
        active=np.all(upper>=xy.min(axis=0),axis=1)&np.all(lower<=xy.max(axis=0),axis=1)
        triangles=triangles[active]
        for lo in range(0,len(xy),128):
            queries=xy[lo:lo+128]
            batch=max(1,target//max(len(queries),1))
            for start in range(0,len(triangles),batch):
                tri=triangles[start:start+batch].copy()
                area=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])[:,2]
                tri=tri[np.abs(area)>1e-20]
                if not len(tri):
                    continue
                area=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])[:,2]
                reverse=area<0
                temp=tri[reverse,1].copy()
                tri[reverse,1]=tri[reverse,2]
                tri[reverse,2]=temp
                tests=[]
                weights=[]
                for edge in range(3):
                    a,b=tri[:,edge],tri[:,(edge+1)%3]
                    dx=b[:,0]-a[:,0]
                    dy=b[:,1]-a[:,1]
                    cross=dx[None,:]*(queries[:,None,1]-a[None,:,1])-dy[None,:]*(queries[:,None,0]-a[None,:,0])
                    inclusive=(dy>0)|((dy==0)&(dx<0))
                    tests.append((cross>0)|((cross==0)&inclusive[None,:]))
                    weights.append(cross)
                inside=tests[0]&tests[1]&tests[2]
                row,col=np.nonzero(inside)
                if not len(row):
                    continue
                total=weights[0][row,col]+weights[1][row,col]+weights[2][row,col]
                z=(weights[1][row,col]*tri[col,0,2]+weights[2][row,col]*tri[col,1,2]+weights[0][row,col]*tri[col,2,2])/total
                cuts=np.searchsorted(axes[2],z,side="left")
                np.add.at(crossings,(lo+row,cuts),1)
    above=np.cumsum(crossings[:,::-1],axis=1)[:,::-1][:,1:]
    inside=(above.reshape(shape)%2)==1
    return np.where(inside,-distance,distance).astype(np.float32)
