"""Local hostile fixtures for the experimental JVM metadata inventory."""
import io
import json
import struct
import sys
import warnings
import zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).with_name('prototypes')))
from jvm_archive_inventory import inventory, Limits


def zipped(items):
    stream = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', UserWarning)
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, payload in items:
                archive.writestr(name, payload)
    return stream.getvalue()


meta = 'META-INF/maven/org.example/library/pom.properties'
properties = b'groupId=org.example\nartifactId=library\nversion=1.2.3\n'
jar = zipped([(meta, properties)])
war = zipped([('WEB-INF/lib/library.jar', jar), ('WEB-INF/web.xml', b'<web-app/>')])
result = inventory(war)
assert result['status'] == 'metadata_only' and len(result['components']) == 1
assert result['components'][0]['purl'] == 'pkg:maven/org.example/library@1.2.3'
assert result['components'][0]['metadata_path'].endswith('library.jar!/'+meta)
assert result['dependency_completeness'] == 'unknown' and not result['feeds_checked']
assert inventory(zipped([('WEB-INF/lib/library-1.2.3.jar', zipped([]))]))['components'] == []
assert inventory(b'not a zip')['status'] == 'partial'
for limits in (Limits(archive_bytes=10), Limits(entries=1), Limits(archives=1), Limits(depth=0), Limits(read_bytes=10), Limits(metadata_bytes=10)):
    checked = inventory(war, limits=limits)
    assert checked['status'] == 'partial' and not checked['components']
assert inventory(zipped([(meta, properties*3000)]))['status'] == 'partial'
assert inventory(zipped([('../bad.jar', jar)]))['status'] == 'partial'
assert inventory(zipped([(meta, properties+b'version=9\n')]))['status'] == 'partial'
assert inventory(zipped([(meta, properties.replace(b'1.2.3', b'1\\u002e2'))]))['status'] == 'partial'
assert inventory(zipped([(meta, properties.replace(b'library', b'other'))]))['status'] == 'partial'
assert inventory(zipped([(meta, properties), (meta, properties)]))['status'] == 'partial'
assert inventory(zipped([('WEB-INF/lib/corrupt.jar', b'bad')]))['status'] == 'partial'
wrong_count = bytearray(jar)
end = wrong_count.rfind(b'PK\x05\x06')
struct.pack_into('<HH', wrong_count, end+8, 0, 0)
assert inventory(bytes(wrong_count))['status'] == 'partial'
assert inventory(jar+b'trailing bytes')['status'] == 'partial'
assert inventory(zipped([(meta, properties+b'#'+b'x'*100000)]), limits=Limits(metadata_bytes=200000, compression_ratio=2))['status'] == 'partial'
# A broken DEFLATE member previously raised zlib.error out of inventory().
corrupt = bytearray(jar)
filename_length, extra_length = struct.unpack_from('<HH', corrupt, 26)
payload_start = 30+filename_length+extra_length
with zipfile.ZipFile(io.BytesIO(jar)) as archive:
    member = archive.infolist()[0]
corrupt[payload_start:payload_start+member.compress_size] = b'\xff'*member.compress_size
broken_then_valid = zipped([('WEB-INF/lib/broken.jar', bytes(corrupt)), ('WEB-INF/lib/valid.jar', jar)])
checked = inventory(broken_then_valid)
assert checked['status'] == 'partial' and len(checked['components']) == 1
assert any(issue['reason']=='member_read_failed:error' for issue in checked['issues'])
assert checked['components'][0]['archive_path'].endswith('/valid.jar')
assert checked['counters']['reserved_read_bytes'] > checked['counters']['read_bytes']
limited = inventory(broken_then_valid, limits=Limits(read_bytes=len(corrupt)+member.file_size))
assert limited['status'] == 'partial' and not limited['components']
assert any(issue['reason']=='read_budget' for issue in limited['issues'])
bad_crc = bytearray(jar)
central = bad_crc.find(b'PK\x01\x02')
struct.pack_into('<I', bad_crc, central+16, 0)
crc_checked = inventory(zipped([('WEB-INF/lib/broken.jar',bytes(bad_crc)), ('WEB-INF/lib/valid.jar',jar)]))
assert crc_checked['status']=='partial' and len(crc_checked['components'])==1
assert any(issue['reason']=='member_read_failed:BadZipFile' for issue in crc_checked['issues'])
print(json.dumps({'pass':True,'scope':'synthetic parser and hostile limits only; no downloads/feed checks',
                  'valid_inventory':result, 'corrupt_deflate':checked,
                  'corrupt_read_budget':limited, 'bad_crc':crc_checked}))
