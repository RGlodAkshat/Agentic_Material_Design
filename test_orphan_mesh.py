import json
from abaqus import Mdb, mdb
from abaqusConstants import *
from part import *

Mdb()
model = mdb.models['Model-1']
with open('geometry/gyroid_30_smoke_mesh.json') as handle:
    data = json.load(handle)
node_labels = tuple(range(1, len(data['vertices_mm']) + 1))
node_coordinates = tuple(tuple(point) for point in data['vertices_mm'])
element_labels = tuple(range(1, len(data['triangles']) + 1))
element_connectivity = tuple(tuple(face) for face in data['triangles'])
part = model.PartFromNodesAndElements(
    name='TPMS', dimensionality=THREE_D, type=DEFORMABLE_BODY,
    nodes=(node_labels, node_coordinates),
    elements=(('S3', element_labels, element_connectivity),))
with open('geometry/part_names.txt', 'w') as handle:
    handle.write('parts=%s\n' % repr(model.parts.keys()))
    handle.write('nodes=%d, elements=%d, faces=%d\n' %
                 (len(part.nodes), len(part.elements), len(part.faces)))
