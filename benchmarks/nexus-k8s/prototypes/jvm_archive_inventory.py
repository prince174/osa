"""Experimental metadata inventory only; never executes or extracts ZIP members.

Not connected to OSA workers. Coordinates come only from embedded pom.properties,
not library filenames. A successful traversal does not prove dependency completeness.
"""
from dataclasses import dataclass
import hashlib
import io
import re
import struct
from urllib.parse import quote
import zipfile
import zlib


@dataclass(frozen=True)
class Limits:
    archive_bytes: int = 64 * 1024 * 1024
    read_bytes: int = 128 * 1024 * 1024
    entries: int = 20000
    archives: int = 256
    depth: int = 2
    metadata_bytes: int = 64 * 1024
    compression_ratio: int = 1000

    def __post_init__(self):
        # Negative read sizes can mean "read everything" to Python streams.
        # Reject malformed configuration before download or subprocess creation.
        for name in self.__dataclass_fields__:
            value=getattr(self,name)
            if type(value) is not int or value<0:
                raise ValueError('Invalid JVM parser limit: '+name)


def coordinates(payload):
    """Accept a conservative literal subset of Java properties; reject ambiguity."""
    values = {}
    for raw in payload.decode('iso-8859-1').splitlines():
        line = raw.strip()
        if not line or line.startswith(('#', '!')):
            continue
        # Escapes/continuations and alternate separators require a full Java parser.
        if '\\' in line or '=' not in line:
            raise ValueError('unsupported_properties_syntax')
        key, value = (part.strip() for part in line.split('=', 1))
        if key in values:
            raise ValueError('duplicate_property')
        values[key] = value
    result = tuple(values.get(key, '') for key in ('groupId', 'artifactId', 'version'))
    if any(not value or len(value) > 512 or not re.fullmatch(r'[A-Za-z0-9_.+~-]+', value) for value in result):
        raise ValueError('invalid_or_unsupported_coordinates')
    return result


def inventory(data, name='archive.war', limits=Limits()):
    rows, issues, without_metadata = [], [], []
    counters = {'archives': 0, 'entries': 0, 'read_bytes': 0, 'reserved_read_bytes': 0}
    stopped = False

    def issue(path, reason):
        issues.append({'path': path, 'reason': reason})

    def read(archive, member, path, cap):
        nonlocal stopped
        if member.file_size > cap or member.file_size > limits.read_bytes - counters['reserved_read_bytes']:
            issue(path, 'read_budget'); stopped = True; return None
        if member.flag_bits & 1 or member.file_size > max(1, member.compress_size) * limits.compression_ratio:
            issue(path, 'encrypted_or_compression_ratio'); return None
        # Failed decompressions also consume budget, preventing repeated corrupt
        # members from bypassing the aggregate read limit.
        counters['reserved_read_bytes'] += member.file_size
        try:
            with archive.open(member) as stream:
                payload = stream.read(member.file_size + 1)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError, zlib.error) as error:
            issue(path, 'member_read_failed:' + type(error).__name__)
            return None
        counters['read_bytes'] += len(payload)
        if len(payload) != member.file_size or counters['read_bytes'] > limits.read_bytes:
            issue(path, 'size_mismatch'); stopped = True; return None
        return payload

    def visit(blob, path, depth):
        nonlocal stopped
        if stopped:
            return
        if len(blob) > limits.archive_bytes or counters['archives'] >= limits.archives:
            issue(path, 'archive_budget'); stopped = True; return
        counters['archives'] += 1
        try:
            # Bound central-directory parsing before ZipFile allocates ZipInfo objects.
            end = blob.rfind(b'PK\x05\x06', max(0, len(blob)-65557))
            if end < 0 or len(blob)-end < 22:
                raise zipfile.BadZipFile('Missing end record')
            disk, start_disk, disk_count, count, size, offset, comment = struct.unpack_from('<4H2IH', blob, end+4)
            if (disk or start_disk or disk_count != count or count == 65535 or
                    offset+size != end or end+22+comment != len(blob)):
                issue(path, 'unsupported_zip_layout'); return
            cursor, actual = offset, 0
            while cursor < end:
                if cursor+46 > end or blob[cursor:cursor+4] != b'PK\x01\x02':
                    raise zipfile.BadZipFile('Invalid central directory')
                filename, extra, note = struct.unpack_from('<3H', blob, cursor+28)
                cursor += 46+filename+extra+note
                actual += 1
                if actual > limits.entries-counters['entries']:
                    issue(path, 'entry_budget'); stopped = True; return
            if cursor != end or actual != count:
                raise zipfile.BadZipFile('Inconsistent entry count')
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                members = archive.infolist()
                if len(members) > limits.entries - counters['entries']:
                    issue(path, 'entry_budget'); stopped = True; return
                counters['entries'] += len(members)
                seen, found = set(), False
                for member in members:
                    child = path + '!/' + member.filename
                    parts = member.filename.split('/')
                    if member.filename in seen:
                        issue(child, 'duplicate_member'); continue
                    seen.add(member.filename)
                    if member.filename.startswith('/') or '\\' in member.filename or '..' in parts:
                        issue(child, 'unsafe_member_path'); continue
                    metadata = (len(parts) == 5 and parts[:2] == ['META-INF', 'maven']
                                and parts[-1] == 'pom.properties')
                    nested = member.filename.lower().endswith(('.jar', '.war', '.ear'))
                    if not metadata and not nested:
                        continue
                    if nested and depth >= limits.depth:
                        issue(child, 'depth_budget'); continue
                    payload = read(archive, member, child, limits.metadata_bytes if metadata else limits.archive_bytes)
                    if payload is None:
                        continue
                    if metadata:
                        try:
                            group, artifact, version = coordinates(payload)
                            if parts[2:4] != [group, artifact]:
                                raise ValueError('metadata_path_mismatch')
                            purl = 'pkg:maven/' + quote(group, safe='') + '/' + quote(artifact, safe='') + '@' + quote(version, safe='')
                            rows.append({'purl': purl, 'group': group, 'artifact': artifact, 'version': version,
                                         'archive_path': path, 'metadata_path': child,
                                         'archive_sha256': hashlib.sha256(blob).hexdigest()})
                            found = True
                        except ValueError as error:
                            issue(child, str(error))
                    else:
                        visit(payload, child, depth+1)
                    if stopped:
                        break
                if not found:
                    without_metadata.append(path)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError) as error:
            issue(path, 'invalid_zip:' + type(error).__name__)

    visit(data, name, 0)
    return {'status': 'partial' if issues else 'metadata_only', 'components': rows,
            'issues': issues, 'archives_without_coordinates': without_metadata, 'counters': counters,
            'dependency_completeness': 'unknown', 'feeds_checked': False}
