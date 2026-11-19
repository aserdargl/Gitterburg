"""Global numerical operations retain their semantics with bounded disk batches."""

import numpy as np
import pytest
from scipy.ndimage import distance_transform_edt,gaussian_filter

from services.disk_volume import DiskVolume
from services.disk_volume_transforms import disk_distance_transform,disk_fft
from services.disk_voxel_connectivity import enforce_disk_connectivity
from services.advanced_porous_print_connectivity import enforce_print_connectivity


@pytest.mark.parametrize("dtype",[np.float32,np.float64])
def test_masked_radix_quantiles_are_exact(tmp_path,dtype):
    values=np.random.default_rng(18).standard_normal((9,7,11)).astype(dtype)
    active=np.random.default_rng(3).random(values.shape)>.3
    volume=DiskVolume(tmp_path/"values.npy",values.shape,dtype)
    mask=DiskVolume(tmp_path/"mask.npy",values.shape,bool)
    volume.write((slice(None),)*3,values)
    mask.write((slice(None),)*3,active)
    for q in (.01,.37,.9):
        assert volume.quantile(q,100,mask)==pytest.approx(float(np.quantile(values[active],q)),abs=1e-7)
        assert volume.quantile(q,100,mask,method="inverted_cdf")==float(np.quantile(values[active],q,method="inverted_cdf"))


def test_global_fft_and_inverse_match_reference(tmp_path):
    values=np.random.default_rng(6).normal(size=(9,7,11))
    volume=DiskVolume(tmp_path/"source.npy",values.shape,np.float64)
    volume.write((slice(None),)*3,values)
    transformed=disk_fft(volume,tmp_path/"fft",128)
    np.testing.assert_allclose(transformed.read((slice(None),)*3),np.fft.fftn(values),atol=1e-12)
    inverse=disk_fft(transformed,tmp_path/"inverse",128,inverse=True)
    np.testing.assert_allclose(inverse.read((slice(None),)*3).real,values,atol=1e-12)


def test_global_distance_and_nearest_points_match_reference(tmp_path):
    binary=np.random.default_rng(8).random((9,7,11))>.25
    volume=DiskVolume(tmp_path/"binary.npy",binary.shape,bool)
    volume.write((slice(None),)*3,binary)
    distances,nearest=disk_distance_transform(volume,tmp_path/"distance",128,return_nearest=True,sampling=(.5,2.,3.))
    expected,indices=distance_transform_edt(binary,return_indices=True,sampling=(.5,2.,3.))
    np.testing.assert_allclose(distances.read((slice(None),)*3),expected,atol=1e-12)
    np.testing.assert_array_equal(nearest.read((slice(None),)*3),np.ravel_multi_index(indices,binary.shape))


@pytest.mark.parametrize("mode",["wrap","reflect","nearest"])
def test_filter_halos_preserve_global_boundary_conditions(tmp_path,mode):
    values=np.random.default_rng(7).standard_normal((11,9,13)).astype(np.float32)
    volume=DiskVolume(tmp_path/"noise.npy",values.shape)
    volume.write((slice(None),)*3,values)
    volume.gaussian(1.2,mode,200)
    np.testing.assert_array_equal(volume.read((slice(None),)*3),gaussian_filter(values,1.2,mode=mode))


@pytest.mark.parametrize("method",["Remove Islands","Bridge Islands"])
@pytest.mark.parametrize("direction",["X+","Z-"])
def test_connected_components_and_bridges_match_global_solver(tmp_path,method,direction):
    binary=np.random.default_rng(22).random((9,7,11))>.65
    volume=DiskVolume(tmp_path/"solid.npy",binary.shape,bool)
    volume.write((slice(None),)*3,binary)
    expected=enforce_print_connectivity(binary,method,direction)
    profile=enforce_disk_connectivity(volume,tmp_path,method,direction,128)
    assert profile["components"]==expected.component_count
    assert profile["removed_voxels"]==expected.removed_voxels
    assert profile["bridge_voxels"]==expected.bridge_voxels
    np.testing.assert_array_equal(volume.read((slice(None),)*3),expected.binary)
