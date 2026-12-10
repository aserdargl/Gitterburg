"""Indexed mesh exports with disk-backed shared vertices and bounded buffers."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from services.disk_mesh_validation import DiskMeshValidator
from services.model_mesh_parts import iter_model_mesh_parts
from services.native_indexed_mesh import BATCH_ROWS, create_encoder, write_indexed_mesh
from services.work_directory import disk_write_guard, publish_work_file, temporary_work_directory


def export_chunked_mesh(path, model, mesh_format):
    with temporary_work_directory(prefix="gitterburg-export-index-") as folder:
        directory = Path(folder)
        staged = directory / "mesh"
        with DiskMeshValidator(directory, index_only=True) as index, (directory / "faces.bin").open("w+b") as spool:
            faces = 0
            for part in iter_model_mesh_parts(model):
                indexed = index.index_faces(part)
                with disk_write_guard(directory, indexed.nbytes):
                    indexed.tofile(spool)
                faces += len(indexed)
            spool.seek(0)
            connection = index.connection
            count = connection.execute("SELECT coalesce(max(id), 0) FROM vertices").fetchone()[0]
            _write(staged, mesh_format, connection, spool, count, faces)
        publish_work_file(staged, Path(path))


def _vertices(connection):
    cursor = connection.execute("SELECT x,y,z FROM vertices ORDER BY id")
    while rows := cursor.fetchmany(BATCH_ROWS):
        yield np.asarray(rows, dtype=np.float64)


def _faces(spool):
    while (batch := np.fromfile(spool, dtype=np.int64, count=BATCH_ROWS * 3)).size:
        yield batch.reshape(-1, 3)


def _lines(stream,rows,formatter):
    stream.write("".join(formatter(*row) for row in rows).encode("ascii"))


def _write(path,kind,connection,spool,count,faces):
    if kind not in {"3MF", "OBJ", "PLY", "VTP"}:
        raise ValueError(f"Unsupported mesh export format: {kind}")
    encoder = create_encoder(kind, count, faces)
    if kind=="3MF":
        from services.three_mf_package import _content_types_xml,_relationships_xml
        from services.three_mf_package_constants import (CONTENT_TYPES_PATH,RELATIONSHIP_PATH,
                                                        THREE_MF_MODEL_PATH,THREE_MF_NAMESPACE)

        with ZipFile(path,"w",ZIP_DEFLATED,allowZip64=True) as package:
            package.writestr(CONTENT_TYPES_PATH,_content_types_xml())
            package.writestr(RELATIONSHIP_PATH,_relationships_xml())
            with package.open(THREE_MF_MODEL_PATH,"w",force_zip64=True) as stream:
                if encoder is not None:
                    write_indexed_mesh(stream, encoder, _vertices(connection), _faces(spool), faces)
                    return
                stream.write((f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" '
                              f'xmlns="{THREE_MF_NAMESPACE}"><resources><object id="1" type="model">'
                              '<mesh><vertices>').encode("ascii"))
                for batch in _vertices(connection):
                    _lines(stream,batch,lambda x,y,z:f'<vertex x="{x:.17g}" y="{y:.17g}" z="{z:.17g}"/>')
                stream.write(b'</vertices><triangles>')
                for batch in _faces(spool):
                    _lines(stream,batch,lambda a,b,c:f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
                stream.write(b'</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
        return
    with path.open("wb") as stream:
        if encoder is not None:
            write_indexed_mesh(stream, encoder, _vertices(connection), _faces(spool), faces)
            return
        if kind=="PLY":
            index_type="int" if count<=np.iinfo(np.int32).max else "int64"
            stream.write((f'ply\nformat binary_little_endian 1.0\nelement vertex {count}\n'
                          'property double x\nproperty double y\nproperty double z\n'
                          f'element face {faces}\nproperty list uchar {index_type} vertex_indices\nend_header\n').encode("ascii"))
        elif kind=="VTP":
            stream.write((f'<?xml version="1.0"?><VTKFile type="PolyData" version="0.1" byte_order="LittleEndian">'
                          f'<PolyData><Piece NumberOfPoints="{count}" NumberOfPolys="{faces}">'
                          '<Points><DataArray type="Float64" NumberOfComponents="3" format="ascii">').encode("ascii"))
        for batch in _vertices(connection):
            if kind=="PLY":
                stream.write(batch.astype("<f8",copy=False).tobytes())
            else:
                prefix="v " if kind=="OBJ" else ""
                _lines(stream,batch,lambda x,y,z:f'{prefix}{x:.17g} {y:.17g} {z:.17g}\n')
        if kind=="VTP":
            stream.write(b'</DataArray></Points><Polys><DataArray type="Int64" Name="connectivity" format="ascii">')
        for batch in _faces(spool):
            if kind=="PLY":
                dtype=np.dtype([("size","u1"),("indices","<i4" if index_type=="int" else "<i8",(3,))])
                records=np.empty(len(batch),dtype)
                records["size"] = 3
                records["indices"] = batch
                stream.write(records.tobytes())
            elif kind=="OBJ":
                _lines(stream,batch+1,lambda a,b,c:f'f {a} {b} {c}\n')
            else:
                _lines(stream,batch,lambda a,b,c:f'{a} {b} {c}\n')
        if kind=="VTP":
            stream.write(b'</DataArray><DataArray type="Int64" Name="offsets" format="ascii">')
            for start in range(0,faces,BATCH_ROWS):
                stream.write(" ".join(str(3*(i+1)) for i in range(start,min(start+BATCH_ROWS,faces))).encode("ascii")+b' ')
            stream.write(b'</DataArray></Polys></Piece></PolyData></VTKFile>')
