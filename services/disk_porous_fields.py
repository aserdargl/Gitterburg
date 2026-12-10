"""Stateful porous solvers with disk volumes and globally synchronized steps."""

from pathlib import Path
from math import prod
from types import SimpleNamespace

import numpy as np

from core.rust_backend import RustGridBackend
from services.disk_volume import DiskVolume,volume_tiles
from services.disk_volume_transforms import disk_fft,disk_distance_transform
from services.disk_voxel_connectivity import enforce_disk_connectivity
from services.model_service_fields import _raise_if_cancelled,set_generation_stage

_RUST_POROUS = RustGridBackend()


class _Placement:
    def __init__(self,volume,tiles,prefix=()):
        self.volume,self.tiles,self.prefix=volume,tiles,prefix

    def __getitem__(self,index):
        prefix=(*self.prefix,index)
        return self.tiles[int(self.volume.read(prefix))] if len(prefix)==3 else _Placement(self.volume,self.tiles,prefix)


class DiskPorousFields:
    def __init__(self,directory,shape,lengths,values,target,cancel_check):
        self.directory,self.shape,self.lengths=Path(directory),tuple(shape),tuple(lengths)
        self.values,self.target,self.cancel_check=values,target,cancel_check
        self.serial=0
        self.preview=bool(values.get("_preview",False))
        self.profile={}
        self.description=""
        self.label="Porous Field"
        self.porous_tile_generator = _RUST_POROUS.porous_tile_generator(binary=True)
        self.mask=self.new("mask",bool)
        from services.advanced_porous_boundary import boundary_mask

        for core in volume_tiles(shape,target):
            _raise_if_cancelled(cancel_check)
            vectors=[np.asarray(np.arange(part.start,part.stop)*length/max(n-1,1),np.float32)
                     for part,n,length in zip(core,shape,lengths)]
            xyz=np.broadcast_arrays(*np.meshgrid(*vectors,indexing="ij",sparse=True))
            self.mask.write(core,boundary_mask(*xyz,lengths,str(values.get("boundary","Cuboid")),float(values.get("radius",1.))))

    def new(self,label,dtype=np.float32,shape=None):
        self.serial+=1
        return DiskVolume(self.directory/f"{label}-{self.serial}.npy",self.shape if shape is None else shape,dtype)

    def points(self,volume):
        for start in range(0,volume.size,self.target):
            _raise_if_cancelled(self.cancel_check)
            yield start,min(start+self.target,volume.size)

    def transform(self,source,label,function,dtype=None):
        output=self.new(label,source.dtype if dtype is None else dtype)
        for start,stop in self.points(source):
            output.flat_write(start,np.asarray(function(source.flat_read(start,stop)),output.dtype))
        return output

    def binary(self,field,threshold):
        output=self.new("binary",bool)
        for start,stop in self.points(field):
            values = field.flat_read(start, stop)
            mask = self.mask.flat_read(start, stop)
            binary = None
            if self.porous_tile_generator is not None and np.result_type(values, threshold) == values.dtype:
                binary = _RUST_POROUS.porous_threshold_binary(values, mask, float(threshold))
            if binary is None:
                binary = (values >= threshold) & mask
            output.flat_write(start, binary)
        self.ensure_mixed(output)
        return output

    def ensure_mixed(self,binary):
        inside=solid=0
        center=np.zeros(3,np.float64)
        for start,stop in self.points(binary):
            mask=self.mask.flat_read(start,stop)
            inside+=int(np.count_nonzero(mask))
            solid+=int(np.count_nonzero(binary.flat_read(start,stop)[mask]))
            if mask.any():
                center+=np.column_stack(np.unravel_index(np.arange(start,stop)[mask],self.shape)).sum(axis=0)
        if not inside or 0<solid<inside:
            return
        center/=inside
        best=-np.inf if solid else np.inf
        chosen=None
        for start,stop in self.points(binary):
            mask=self.mask.flat_read(start,stop)
            if not mask.any():
                continue
            indices=np.arange(start,stop)[mask]
            points=np.column_stack(np.unravel_index(indices,self.shape))
            distances=np.sum((points-center)**2,axis=1)
            local=int(np.argmax(distances) if solid else np.argmin(distances))
            value=float(distances[local])
            if (solid and value>best) or (not solid and value<best):
                best=value
                chosen=points[local]
        binary.write(tuple(chosen),not bool(solid))

    def gaussian_random_field(self):
        from services.advanced_porous_gaussian_random_field import _correlation_length,_threshold

        field=self.new("grf")
        field.random_normal(np.random.default_rng(int(self.values.get("random_seed",42))),self.target,self.cancel_check)
        field.gaussian(_correlation_length(self.values),"wrap",self.target,self.cancel_check)
        field.normalize(self.target,self.cancel_check)
        self.label="Gaussian Random Field"
        self.description="Correlated Gaussian random field | disk blocks"
        return self.binary(field,_threshold(self.values)),field

    def reaction_diffusion(self):
        import services.advanced_porous_reaction_diffusion as rd

        p=rd._reaction_parameters(self.values,self.preview)
        u,v=self.new("u"),self.new("v")
        u.random_normal(p.rng,self.target,self.cancel_check)
        for start,stop in self.points(u):
            u.flat_write(start,1.+p.noise*u.flat_read(start,stop))
        spans,margins=rd._patch_spans(self.shape),rd._patch_margins(rd._patch_spans(self.shape))
        for _ in range(rd._seed_count(self.shape,self.preview)):
            _raise_if_cancelled(self.cancel_check)
            patch=rd._patch_slices(self.shape,p,spans,margins)
            local_shape=tuple(part.stop-part.start for part in patch)
            for volume,base,scale,minimum in ((v,rd.V_PATCH_BASE,p.noise,False),(u,rd.U_PATCH_BASE,rd.U_PATCH_VARIATION,True)):
                for start in range(0,prod(local_shape),self.target):
                    _raise_if_cancelled(self.cancel_check)
                    stop=min(start+self.target,prod(local_shape))
                    points=np.column_stack(np.unravel_index(np.arange(start,stop),local_shape))
                    points+=np.asarray([part.start for part in patch])
                    values=base+scale*p.rng.random(stop-start,dtype=np.float32)
                    previous=volume.read_points(points)
                    volume.write_points(points,np.minimum(previous,values) if minimum else np.maximum(previous,values))
        next_u,next_v=self.new("next-u"),self.new("next-v")
        snapshot=None
        preview_step=max(rd.MIN_ITERATIONS,p.iterations//rd.PREVIEW_STEP_DIVISOR)
        for step in range(p.iterations):
            set_generation_stage(f"Reaction-Diffusion iteration {step+1}/{p.iterations}")
            for core in volume_tiles(self.shape,self.target,(1,1,1)):
                _raise_if_cancelled(self.cancel_check)
                local=rd._ReactionState(u.halo(core,(1,1,1)),v.halo(core,(1,1,1)))
                rd._advance_state(local,p)
                next_u.write(core,local.u[1:-1,1:-1,1:-1])
                next_v.write(core,local.v[1:-1,1:-1,1:-1])
            u,next_u=next_u,u
            v,next_v=next_v,v
            if self.preview and step==preview_step:
                snapshot=self.new("rd-snapshot")
                snapshot.copy_from(v,self.target,self.cancel_check)
        field=self.new("rd-field")
        for start,stop in self.points(field):
            field.flat_write(start,v.flat_read(start,stop)-rd.FINAL_U_WEIGHT*u.flat_read(start,stop))
        field.normalize(self.target,self.cancel_check)
        visual=snapshot if snapshot is not None else field
        if snapshot is not None:
            visual.normalize(self.target,self.cancel_check)
        for volume in (u,v,next_u,next_v):
            volume.close()
        self.label=rd._visualization_label(self.preview)
        self.description=rd._description(p)+" | disk blocks"
        return self.binary(field,p.threshold),visual

    def spinodal(self):
        from scipy.fft import fftfreq

        import services.advanced_porous_spinodal as ch
        from services.cahn_hilliard_step import chemical_bulk_and_curvature, step_spectrum

        p=ch._settings(self.values,self.preview)
        field=self.new("phi",np.float64)
        field.random_normal(p.rng,self.target,self.cancel_check)
        total=0.
        for start,stop in self.points(field):
            values=p.initial_noise*field.flat_read(start,stop)
            total+=float(values.sum())
            field.flat_write(start,values)
        mean=total/field.size
        for start,stop in self.points(field):
            field.flat_write(start,field.flat_read(start,stop)-mean+2*p.density_fraction-1.)
        settings=ch._solver_settings(p)
        waves=[(2*np.pi*fftfreq(n))**2 for n in self.shape]
        time_mobility = settings.time_step * settings.mobility
        epsilon_squared = settings.epsilon ** 2
        snapshot=None
        snapshot_step=max(1,p.iterations//ch.PREVIEW_STEP_DIVISOR)
        for step in range(1,p.iterations+1):
            set_generation_stage(f"Cahn-Hilliard iteration {step}/{p.iterations}")
            curvature=0.
            bulk=self.new("chemical",np.float64)
            for start,stop in self.points(field):
                values, block_curvature = chemical_bulk_and_curvature(field.flat_read(start, stop))
                curvature = max(curvature, block_curvature)
                bulk.flat_write(start, values)
            stabilization=max(settings.stabilization,curvature)
            spectrum=disk_fft(field,self.directory/f"fft-field-{step}",self.target,self.cancel_check)
            chemical=disk_fft(bulk,self.directory/f"fft-bulk-{step}",self.target,self.cancel_check)
            bulk.close()
            numerator=self.new("spectrum",np.complex128)
            for core in volume_tiles(self.shape,self.target):
                _raise_if_cancelled(self.cancel_check)
                vectors = tuple(wave[part] for wave, part in zip(waves, core))
                numerator.write(core, step_spectrum(
                    spectrum.read(core), chemical.read(core), vectors,
                    time_mobility, epsilon_squared, stabilization,
                ))
            spectrum.close(); chemical.close()
            inverse=disk_fft(numerator,self.directory/f"ifft-{step}",self.target,self.cancel_check,inverse=True)
            numerator.close()
            for start,stop in self.points(field):
                field.flat_write(start,inverse.flat_read(start,stop).real)
            inverse.close()
            if self.preview and step==snapshot_step:
                snapshot=self.new("ch-snapshot",np.float64)
                snapshot.copy_from(field,self.target,self.cancel_check)
        threshold=field.quantile(1-p.density_fraction,self.target,self.mask,self.cancel_check)
        binary=self.binary(field,threshold)
        self.profile.update(enforce_disk_connectivity(binary,self.directory,
                             str(self.values.get("connectivity_method","Bridge Islands")),
                             str(self.values.get("build_direction","Z+")),self.target,self.cancel_check))
        visual=self.transform(snapshot or field,"ch-visual",lambda x:x,np.float32)
        self.label=ch.FIELD_LABEL
        self.description=ch._description(p.iterations,"CPU disk")
        return binary,visual

    def wang_tile(self):
        import services.advanced_porous_wang_tile as wang

        settings=wang._settings(self.values,self.preview)
        tiles=[]
        size=settings.tile_size
        for tile_id in range(wang.LIBRARY_COUNT):
            edges=tuple(int(v) for v in settings.rng.integers(0,2,size=wang.EDGE_COUNT))
            field=self.new("tile-field",np.float32,(size,)*3)
            for start,stop in self.points(field):
                field.flat_write(start,settings.rng.random(stop-start,dtype=np.float32))
            field.gaussian(wang._library_sigma(size),wang.LIBRARY_SMOOTHING_MODE,self.target,self.cancel_check)
            variation=settings.rng.uniform(-wang.TILE_CORE_VARIATION,wang.TILE_CORE_VARIATION)
            band=max(1,size//wang.TILE_CORE_BAND_DIVISOR)
            for core in volume_tiles(field.shape,self.target):
                _raise_if_cancelled(self.cancel_check)
                values=field.read(core)
                vectors=[np.arange(part.start,part.stop) for part in core]
                xyz=np.meshgrid(*vectors,indexing="ij",sparse=True)
                mask=np.broadcast_to((xyz[0]>=band)&(xyz[0]<size-band)&(xyz[1]>=band)&(xyz[1]<size-band)&
                                     (xyz[2]>=band)&(xyz[2]<size-band),values.shape)
                values[mask]+=variation
                for axis in range(3):
                    for end in range(2):
                        boundary=np.broadcast_to(xyz[axis]==(size-1 if end else 0),values.shape)
                        values[boundary]+=wang.TILE_EDGE_BIAS if edges[2*axis+end] else -wang.TILE_EDGE_BIAS
                field.write(core,values)
            threshold=field.quantile(float(np.clip(wang.THRESHOLD_BASE+settings.porosity_bias,
                                                   wang.MIN_THRESHOLD,wang.MAX_THRESHOLD)),self.target,cancel_check=self.cancel_check)
            binary=self.new("tile-binary",bool,field.shape)
            for start,stop in self.points(field):
                binary.flat_write(start,field.flat_read(start,stop)>=threshold)
            field.close()
            tiles.append(SimpleNamespace(tile_id=tile_id,edges=edges,volume=binary))
        placed_volume=self.new("placed",np.int16,(settings.tile_count,)*3)
        placed=_Placement(placed_volume,tiles)
        field=self.new("wang")
        for ix in range(settings.tile_count):
            for iy in range(settings.tile_count):
                for iz in range(settings.tile_count):
                    _raise_if_cancelled(self.cancel_check)
                    tile=wang._select_tile(settings,tiles,placed,ix,iy,iz)
                    placed_volume.write((ix,iy,iz),tile.tile_id)
                    for core in volume_tiles((size,)*3,self.target):
                        destination=tuple(slice(part.start+offset*size,part.stop+offset*size)
                                          for part,offset in zip(core,(ix,iy,iz)))
                        field.write(destination,tile.volume.read(core).astype(np.float32))
        for tile in tiles:
            tile.volume.close()
        placed_volume.close()
        field.gaussian(wang._field_sigma(size),wang.FIELD_SMOOTHING_MODE,self.target,self.cancel_check)
        threshold=field.quantile(1-wang._density(self.values,settings),self.target,self.mask,self.cancel_check)
        binary=self.binary(field,threshold)
        field.normalize(self.target,self.cancel_check)
        self.label=wang.TILE_OCCUPANCY_LABEL
        self.description="Wang tile stochastic assembly | disk blocks"
        return binary,field

    def stochastic_reconstruction(self):
        import services.advanced_porous_stochastic_reconstruction as recon

        settings=recon._settings(self.values,self.preview)
        binary=self.new("reconstruction",bool)
        for start,stop in self.points(binary):
            binary.flat_write(start,settings.rng.random(stop-start)>=settings.target_porosity)

        def objective(candidate):
            void=self.transform(candidate,"void",lambda x:~x,bool)
            distance,_=disk_distance_transform(void,self.directory/f"objective-{self.serial}",self.target,self.cancel_check)
            void_count=0
            total=0.
            for start,stop in self.points(void):
                active=void.flat_read(start,stop)
                void_count+=int(np.count_nonzero(active))
                total+=float(distance.flat_read(start,stop)[active].sum())
            void.close(); distance.close()
            proxy=2*total/void_count if void_count else 0.
            return (abs(void_count/candidate.size-settings.target_porosity)+recon.OBJECTIVE_PORE_WEIGHT*
                    abs(proxy-settings.target_pore_size)/max(settings.target_pore_size,1.))

        best=objective(binary)
        proposal=self.new("proposal",bool)
        batch=max(recon.MIN_BATCH_COUNT,int(binary.size*recon.VOXEL_BATCH_FRACTION))
        indices=self.new("flips",np.int64,(batch,3))
        for iteration in range(settings.iterations):
            set_generation_stage(f"Stochastic reconstruction iteration {iteration+1}/{settings.iterations}")
            proposal.copy_from(binary,self.target,self.cancel_check)
            for axis in range(3):
                for start in range(0,batch,self.target):
                    _raise_if_cancelled(self.cancel_check)
                    stop=min(start+self.target,batch)
                    indices.write((slice(start,stop),axis),settings.rng.integers(0,self.shape[axis],size=stop-start))
            for start in range(0,batch,self.target):
                _raise_if_cancelled(self.cancel_check)
                coordinates=indices.read((slice(start,min(start+self.target,batch)),slice(None)))
                proposal.write_points(coordinates,~binary.read_points(coordinates))
            candidate=objective(proposal)
            if candidate<=best:
                binary,proposal=proposal,binary
                best=candidate
        indices.close(); proposal.close()
        for start,stop in self.points(binary):
            binary.flat_write(start,binary.flat_read(start,stop)&self.mask.flat_read(start,stop))
        self.ensure_mixed(binary)
        visual=self.transform(binary,"reconstruction-visual",lambda x:x,np.float32)
        visual.gaussian(recon.SMOOTHING_SIGMA,recon.SMOOTHING_MODE,self.target,self.cancel_check)
        self.description=recon._description(best)+" | disk blocks"
        self.label=recon.RECONSTRUCTION_FIELD_LABEL
        return binary,visual
