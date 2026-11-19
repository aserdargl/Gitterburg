"""Indexed mesh exports with disk-backed shared vertices and bounded buffers."""

from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

import numpy as np

from services.disk_mesh_chunks import DiskMeshChunks
from services.disk_mesh_validation import DiskMeshValidator, STITCH_DECIMALS
from services.model_mesh_parts import iter_model_mesh_parts, model_mesh_bounds
from services.work_directory import temporary_work_directory


def export_chunked_mesh(path, model, mesh_format):
    with temporary_work_directory(prefix="gitterburg-export-index-") as directory:
        lower,upper=model_mesh_bounds(model)
        chunks=DiskMeshChunks()
        try:
            with DiskMeshValidator(directory,upper,bounds_min=lower) as validator:
                for part in iter_model_mesh_parts(model):
                    chunks.append(validator.append(part))
                connection=validator.connection
                connection.executescript("""
                    CREATE TABLE export_vertices AS
                        SELECT row_number() OVER (ORDER BY id)-1 AS idx,key,x,y,z FROM vertices;
                    CREATE UNIQUE INDEX export_vertex_key ON export_vertices(key);
                """)
                count=connection.execute("SELECT count(*) FROM export_vertices").fetchone()[0]
                _write(Path(path),mesh_format,connection,chunks,count)
        finally:
            chunks.close()


def _vertices(connection):
    cursor=connection.execute("SELECT x,y,z FROM export_vertices ORDER BY idx")
    while rows:=cursor.fetchmany(8192):
        yield np.asarray(rows,np.float64)


def _faces(connection,chunks):
    for part in chunks:
        vertices=np.ascontiguousarray(np.round(part.vertices,STITCH_DECIMALS)+0.)
        keys=vertices.view(np.dtype((np.void,24))).ravel()
        ids=np.empty(len(keys),np.int64)
        for start in range(0,len(keys),8192):
            connection.execute("DELETE FROM incoming_vertices")
            rows=[(bytes(key),start+i) for i,key in enumerate(keys[start:start+8192])]
            connection.executemany("INSERT INTO incoming_vertices(key,local) VALUES (?,?)",rows)
            for local,index in connection.execute("""SELECT i.local,v.idx FROM incoming_vertices i
                                                       JOIN export_vertices v ON i.key=v.key"""):
                ids[local]=index
        for start in range(0,len(part.faces),8192):
            yield ids[part.faces[start:start+8192]]


def _lines(stream,rows,formatter):
    stream.write("".join(formatter(*row) for row in rows).encode("ascii"))


def _write(path,kind,connection,chunks,count):
    faces=chunks.face_count
    if kind=="3MF":
        from services.three_mf_package import _content_types_xml,_relationships_xml
        from services.three_mf_package_constants import (CONTENT_TYPES_PATH,RELATIONSHIP_PATH,
                                                        THREE_MF_MODEL_PATH,THREE_MF_NAMESPACE)

        with ZipFile(path,"w",ZIP_DEFLATED,allowZip64=True) as package:
            package.writestr(CONTENT_TYPES_PATH,_content_types_xml())
            package.writestr(RELATIONSHIP_PATH,_relationships_xml())
            with package.open(THREE_MF_MODEL_PATH,"w",force_zip64=True) as stream:
                stream.write((f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" '
                              f'xmlns="{THREE_MF_NAMESPACE}"><resources><object id="1" type="model">'
                              '<mesh><vertices>').encode("ascii"))
                for batch in _vertices(connection):
                    _lines(stream,batch,lambda x,y,z:f'<vertex x="{x:.17g}" y="{y:.17g}" z="{z:.17g}"/>')
                stream.write(b'</vertices><triangles>')
                for batch in _faces(connection,chunks):
                    _lines(stream,batch,lambda a,b,c:f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
                stream.write(b'</triangles></mesh></object></resources><build><item objectid="1"/></build></model>')
        return
    if kind not in {"OBJ","PLY","VTP"}:
        raise ValueError(f"Unsupported mesh export format: {kind}")
    with path.open("wb") as stream:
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
        for batch in _faces(connection,chunks):
            if kind=="PLY":
                dtype=np.dtype([("size","u1"),("indices","<i4" if index_type=="int" else "<i8",(3,))])
                records=np.empty(len(batch),dtype)
                records["size"]=3
                records["indices"]=batch
                stream.write(records.tobytes())
            elif kind=="OBJ":
                _lines(stream,batch+1,lambda a,b,c:f'f {a} {b} {c}\n')
            else:
                _lines(stream,batch,lambda a,b,c:f'{a} {b} {c}\n')
        if kind=="VTP":
            stream.write(b'</DataArray><DataArray type="Int64" Name="offsets" format="ascii">')
            for start in range(0,faces,8192):
                stream.write(" ".join(str(3*(i+1)) for i in range(start,min(start+8192,faces))).encode("ascii")+b' ')
            stream.write(b'</DataArray></Polys></Piece></PolyData></VTKFile>')
