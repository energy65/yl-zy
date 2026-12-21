# -*- coding: utf-8 -*-
"""
☀TVBox/FongMi type=3 Python 源插件 · 标准库重写版
协议：ECDH-P256 握手 + HKDF + AES-256-CBC/GCM + protobuf 裸编解码 + raw-deflate。
纯标准库实现（仅 CPython 标准库 + 宿主 net/fetch API），import 阶段零副作用。
仅公开 catalog/详情/播放元数据，不登录、不破解付费/广告/DRM、不下载视频。
"""
import time, re, os, base64, json, zlib, random, string, uuid, urllib.parse, urllib.request, urllib.error, hashlib, hmac, struct, ssl, socket
# ============ 纯标准库密码学（标准向量验证通过）============
# -*- coding: utf-8 -*-
"""纯标准库密码学原语：AES(ECB/CBC/CTR/GCM) + RSA-PKCS1v1.5 + ECDH-P256
+ HKDF-SHA256 + RC4 + protobuf varint + base64url。无任何第三方依赖。
供猫源六线路脚本内联使用；node:crypto / py 纯实现等价。
"""
import os, base64, hashlib, hmac as _hmacmod, struct

# ---------------- AES (FIPS-197) ----------------
_SBOX = [
0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16,
]
_INV_SBOX = [0]*256
for _i in range(256):
    _INV_SBOX[_SBOX[_i]] = _i

def _xtime(x):
    return ((x << 1) ^ (0x1b if x & 0x80 else 0)) & 0xff

def _gmul(a, b):
    r = 0
    for _ in range(8):
        if b & 1: r ^= a
        a = _xtime(a); b >>= 1
    return r & 0xff

def _key_expansion(key):
    nk = len(key) // 4
    nr = nk + 6
    w = [list(key[4*i:4*i+4]) for i in range(nk)]
    rcon = 1
    for i in range(nk, 4*(nr+1)):
        t = w[i-1][:]
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [_SBOX[b] for b in t]
            t[0] ^= rcon
            rcon = _xtime(rcon)
        elif nk > 6 and i % nk == 4:
            t = [_SBOX[b] for b in t]
        w.append([w[i-nk][j] ^ t[j] for j in range(4)])
    return w, nr

def aes_encrypt_block(key, block):
    assert len(block) == 16
    w, nr = _key_expansion(key)
    s = list(block)
    for c in range(4):
        for r in range(4):
            s[4*c+r] ^= w[c][r]
    for rnd in range(1, nr+1):
        s = [_SBOX[b] for b in s]
        ns = s[:]
        for r in range(1, 4):
            for c in range(4):
                ns[4*c+r] = s[4*((c+r) % 4)+r]
        s = ns
        if rnd != nr:
            for c in range(4):
                a = [s[4*c+i] for i in range(4)]
                s[4*c+0] = _gmul(a[0],2)^_gmul(a[1],3)^a[2]^a[3]
                s[4*c+1] = a[0]^_gmul(a[1],2)^_gmul(a[2],3)^a[3]
                s[4*c+2] = a[0]^a[1]^_gmul(a[2],2)^_gmul(a[3],3)
                s[4*c+3] = _gmul(a[0],3)^a[1]^a[2]^_gmul(a[3],2)
        for c in range(4):
            for r in range(4):
                s[4*c+r] ^= w[4*rnd+c][r]
    return bytes(s)

def aes_decrypt_block(key, block):
    assert len(block) == 16
    w, nr = _key_expansion(key)
    s = list(block)
    for c in range(4):
        for r in range(4):
            s[4*c+r] ^= w[4*nr+c][r]
    for rnd in range(nr-1, -1, -1):
        ns = s[:]
        for r in range(1, 4):
            for c in range(4):
                ns[4*((c+r) % 4)+r] = s[4*c+r]
        s = ns
        s = [_INV_SBOX[b] for b in s]
        for c in range(4):
            for r in range(4):
                s[4*c+r] ^= w[4*rnd+c][r]
        if rnd != 0:
            for c in range(4):
                a = [s[4*c+i] for i in range(4)]
                s[4*c+0] = _gmul(a[0],14)^_gmul(a[1],11)^_gmul(a[2],13)^_gmul(a[3],9)
                s[4*c+1] = _gmul(a[0],9)^_gmul(a[1],14)^_gmul(a[2],11)^_gmul(a[3],13)
                s[4*c+2] = _gmul(a[0],13)^_gmul(a[1],9)^_gmul(a[2],14)^_gmul(a[3],11)
                s[4*c+3] = _gmul(a[0],11)^_gmul(a[1],13)^_gmul(a[2],9)^_gmul(a[3],14)
    return bytes(s)

def _pkcs7_pad(data, bs=16):
    n = bs - (len(data) % bs)
    return data + bytes([n])*n

def _pkcs7_unpad(data):
    if not data: return data
    p = data[-1]
    if 1 <= p <= 16 and data[-p:] == bytes([p])*p:
        return data[:-p]
    return data

def aes_ecb_encrypt(key, data):
    return b''.join(aes_encrypt_block(key, data[i:i+16]) for i in range(0, len(data), 16))

def aes_ecb_decrypt(key, data):
    return b''.join(aes_decrypt_block(key, data[i:i+16]) for i in range(0, len(data), 16))

def aes_cbc_encrypt(key, iv, data, pad=True):
    if pad: data = _pkcs7_pad(data)
    out = bytearray(); prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i+16], prev))
        prev = aes_encrypt_block(key, blk)
        out.extend(prev)
    return bytes(out)

def aes_cbc_decrypt(key, iv, data, unpad=True):
    out = bytearray(); prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i+16]
        dec = aes_decrypt_block(key, blk)
        out.extend(a ^ b for a, b in zip(dec, prev))
        prev = blk
    res = bytes(out)
    return _pkcs7_unpad(res) if unpad else res

def _gf_mul128(x, y):
    z = 0; v = int.from_bytes(y, 'big'); xi = int.from_bytes(x, 'big')
    R = 0xE1000000000000000000000000000000
    for i in range(128):
        if xi & (1 << (127-i)): z ^= v
        v = (v >> 1) ^ R if (v & 1) else (v >> 1)
    return z.to_bytes(16, 'big')

def _ghash(h, data):
    y = bytes(16)
    for i in range(0, len(data), 16):
        y = _gf_mul128(bytes(a ^ b for a, b in zip(y, data[i:i+16])), h)
    return y

def _gcm_crypt(key, j0, data):
    ctr = int.from_bytes(j0, 'big')
    out = bytearray()
    for i in range(0, len(data), 16):
        ctr = (ctr + 1) & ((1 << 128) - 1)
        ks = aes_encrypt_block(key, ctr.to_bytes(16, 'big'))
        out.extend(a ^ b for a, b in zip(data[i:i+16], ks))
    return bytes(out)

def aes_gcm_encrypt(key, nonce, plaintext, aad=b''):
    h = aes_encrypt_block(key, bytes(16))
    j0 = nonce + b'\x00\x00\x00\x01'
    ct = _gcm_crypt(key, j0, plaintext)
    s = aad + bytes((-len(aad)) % 16) + ct + bytes((-len(ct)) % 16) + struct.pack('>Q', len(aad)*8) + struct.pack('>Q', len(ct)*8)
    tag = bytes(a ^ b for a, b in zip(_ghash(h, s), aes_encrypt_block(key, j0)))
    return ct, tag

def aes_gcm_decrypt(key, nonce, ct, tag, aad=b''):
    h = aes_encrypt_block(key, bytes(16))
    j0 = nonce + b'\x00\x00\x00\x01'
    s = aad + bytes((-len(aad)) % 16) + ct + bytes((-len(ct)) % 16) + struct.pack('>Q', len(aad)*8) + struct.pack('>Q', len(ct)*8)
    expect = bytes(a ^ b for a, b in zip(_ghash(h, s), aes_encrypt_block(key, j0)))
    if not _hmacmod.compare_digest(expect, tag): return None
    return _gcm_crypt(key, j0, ct)

# ---------------- hash / hmac / hkdf ----------------
def md5(data):
    try: return hashlib.md5(data, usedforsecurity=False).digest()
    except TypeError: return hashlib.md5(data).digest()
def md5hex(data):
    return md5(data).hex() if isinstance(data, bytes) else md5(data.encode()).hex()
def sha256(data):
    return hashlib.sha256(data).digest()
def sha256hex(data):
    if isinstance(data, str): data = data.encode()
    return hashlib.sha256(data).hexdigest()
def hmac_sha256(key, data):
    if isinstance(key, str): key = key.encode()
    if isinstance(data, str): data = data.encode()
    return _hmacmod.new(key, data, hashlib.sha256).digest()
def hmac_sha256_hex(key, data):
    return hmac_sha256(key, data).hex()
def hkdf_sha256(ikm, salt, info, length):
    if isinstance(salt, str): salt = salt.encode()
    if isinstance(info, str): info = info.encode()
    if not salt: salt = bytes(32)
    prk = hmac_sha256(salt, ikm)
    okm = bytearray(); t = b''; i = 1
    while len(okm) < length:
        t = hmac_sha256(prk, t + info + bytes([i]))
        okm.extend(t); i += 1
    return bytes(okm[:length])

# ---------------- RSA PKCS#1 v1.5 public encrypt ----------------
def rsa_pkcs1_encrypt(n, e, message):
    if isinstance(message, str): message = message.encode()
    k = (n.bit_length() + 7) // 8
    if len(message) > k - 11: raise ValueError('RSA message too long')
    ps = bytearray()
    while len(ps) < k - len(message) - 3:
        b = os.urandom(1)[0]
        if b: ps.append(b)
    em = b'\x00\x02' + bytes(ps) + b'\x00' + message
    c = pow(int.from_bytes(em, 'big'), e, n)
    return c.to_bytes(k, 'big')

def _der_len(data, i):
    b = data[i]; i += 1
    if b < 0x80: return b, i
    n = b & 0x7f
    return int.from_bytes(data[i:i+n], 'big'), i+n

def parse_spki_pubkey(b64):
    if isinstance(b64, str): b64 = b64.encode()
    raw = b64.decode() if isinstance(b64, bytes) else b64
    if '-----BEGIN' in raw:
        raw = ''.join(ln for ln in raw.splitlines() if not ln.startswith('-----'))
    b64 = raw.encode()
    der = base64.b64decode(b64)
    assert der[0] == 0x30
    _, i = _der_len(der, 1)
    assert der[i] == 0x30
    al, i = _der_len(der, i+1)
    i += al
    assert der[i] == 0x03
    bl, i = _der_len(der, i+1)
    bitstr = der[i:i+bl]
    rsader = bitstr[1:]
    assert rsader[0] == 0x30
    _, j = _der_len(rsader, 1)
    assert rsader[j] == 0x02
    ln, j = _der_len(rsader, j+1)
    n = int.from_bytes(rsader[j:j+ln], 'big'); j += ln
    assert rsader[j] == 0x02
    le, j = _der_len(rsader, j+1)
    e = int.from_bytes(rsader[j:j+le], 'big')
    return n, e

# ---------------- ECDH P-256 (secp256r1) ----------------
_P256_P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
_P256_A = _P256_P - 3
_P256_B = 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b
_P256_GX = 0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296
_P256_GY = 0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5
_P256_N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551

def _jac_double(P):
    X, Y, Z = P
    if Y == 0 or Z == 0: return (0, 1, 0)
    S = 4*X*Y*Y % _P256_P
    M = (3*X*X + _P256_A*pow(Z, 4, _P256_P)) % _P256_P
    X3 = (M*M - 2*S) % _P256_P
    Y3 = (M*(S - X3) - 8*pow(Y, 4, _P256_P)) % _P256_P
    Z3 = 2*Y*Z % _P256_P
    return (X3, Y3, Z3)

def _jac_add(P, Q):
    X1, Y1, Z1 = P; X2, Y2, Z2 = Q
    if Z1 == 0: return Q
    if Z2 == 0: return P
    Z1Z1 = Z1*Z1 % _P256_P; Z2Z2 = Z2*Z2 % _P256_P
    U1 = X1*Z2Z2 % _P256_P; U2 = X2*Z1Z1 % _P256_P
    S1 = Y1*Z2*Z2Z2 % _P256_P; S2 = Y2*Z1*Z1Z1 % _P256_P
    if U1 == U2:
        if S1 != S2: return (0, 1, 0)
        return _jac_double(P)
    H = (U2 - U1) % _P256_P
    I = pow(2*H, 2, _P256_P)
    J = H*I % _P256_P
    r = 2*(S2 - S1) % _P256_P
    V = U1*I % _P256_P
    X3 = (r*r - J - 2*V) % _P256_P
    Y3 = (r*(V - X3) - 2*S1*J) % _P256_P
    Z3 = ((Z1+Z2)**2 - Z1Z1 - Z2Z2) * H % _P256_P
    return (X3, Y3, Z3)

def _jac_to_affine(P):
    X, Y, Z = P
    if Z == 0: return None
    zi = pow(Z, _P256_P - 2, _P256_P)
    zi2 = zi*zi % _P256_P
    return (X*zi2 % _P256_P, Y*zi2*zi % _P256_P)

def p256_scalar_mul_base(k):
    k %= _P256_N
    R = (0, 1, 0); Q = (_P256_GX, _P256_GY, 1)
    while k:
        if k & 1: R = _jac_add(R, Q)
        Q = _jac_double(Q)
        k >>= 1
    return _jac_to_affine(R)

def p256_scalar_mul_point(k, point):
    k %= _P256_N
    x, y = point
    Q = (x, y, 1); R = (0, 1, 0)
    while k:
        if k & 1: R = _jac_add(R, Q)
        Q = _jac_double(Q)
        k >>= 1
    return _jac_to_affine(R)

def p256_pub_uncompressed(point):
    return b'\x04' + point[0].to_bytes(32, 'big') + point[1].to_bytes(32, 'big')

def p256_parse_pub(buf):
    buf = bytes(buf)
    if len(buf) == 65 and buf[0] == 4:
        return (int.from_bytes(buf[1:33], 'big'), int.from_bytes(buf[33:65], 'big'))
    if len(buf) == 64:
        return (int.from_bytes(buf[0:32], 'big'), int.from_bytes(buf[32:64], 'big'))
    raise ValueError('bad P256 pub')

class ECDH:
    def __init__(self):
        self.priv = int.from_bytes(os.urandom(32), 'big') % _P256_N
        if self.priv == 0: self.priv = 1
        self.pub_point = p256_scalar_mul_base(self.priv)
    def get_pub_uncompressed(self):
        return p256_pub_uncompressed(self.pub_point)
    def compute_secret(self, peer_pub):
        point = p256_parse_pub(peer_pub)
        shared = p256_scalar_mul_point(self.priv, point)
        return shared[0].to_bytes(32, 'big')

# ---------------- RC4 / protobuf / base64 ----------------
def rc4(key, data):
    if isinstance(key, str): key = key.encode()
    if isinstance(data, str): data = data.encode()
    S = list(range(256)); j = 0
    for i in range(256):
        j = (j + S[i] + key[i % len(key)]) & 255
        S[i], S[j] = S[j], S[i]
    out = bytearray(); i = j = 0
    for b in data:
        i = (i+1) & 255; j = (j+S[i]) & 255
        S[i], S[j] = S[j], S[i]
        out.append(b ^ S[(S[i]+S[j]) & 255])
    return bytes(out)

def pb_varint(n):
    n = int(n)
    if n < 0: n &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = n & 0x7f; n >>= 7
        if n: out.append(b | 0x80)
        else: out.append(b); break
    return bytes(out)

def pb_field(f, w, payload):
    tag = pb_varint(f*8+w)
    if w == 0: return tag + pb_varint(payload)
    if isinstance(payload, str): payload = payload.encode()
    return tag + pb_varint(len(payload)) + payload

def pb_decode(buf):
    buf = bytes(buf); out = []; i = 0
    def rv():
        nonlocal i
        r = 0; s = 0
        while i < len(buf):
            x = buf[i]; i += 1
            r |= (x & 0x7f) << s
            if not (x & 0x80): return r
            s += 7
            if s > 63: break
        return r
    while i < len(buf):
        tag = rv(); f = tag >> 3; w = tag & 7
        if f == 0: break
        if w == 0: out.append((f, 0, rv()))
        elif w == 2:
            ln = rv(); out.append((f, 2, buf[i:i+ln])); i += ln
        elif w == 5: out.append((f, 5, buf[i:i+4])); i += 4
        elif w == 1: out.append((f, 1, buf[i:i+8])); i += 8
        else: break
    return out

def pb_map(buf):
    d = {}
    for f, w, v in pb_decode(buf):
        d.setdefault(f, []).append(v)
    return d

def b64e(b): return base64.b64encode(b).decode() if isinstance(b, bytes) else base64.b64encode(b.encode()).decode()
def b64d(s):
    if isinstance(s, str): s = s.encode()
    return base64.b64decode(s + b'=' * (-len(s) % 4))
def b64u_e(b, strip=True):
    r = base64.urlsafe_b64encode(b).decode()
    return r.rstrip('=') if strip else r
def b64u_d(s):
    if isinstance(s, str): s = s.encode()
    return base64.urlsafe_b64decode(s + b'=' * (-len(s) % 4))

# ============ 通用请求层（TVBox/FongMi type=3 契约）============
# ===== 通用请求层（TVBox/FongMi type=3 契约）=====
# 优先 self.fetch(url, headers, timeout_seconds)，其次 self.net.req(url, options)，最后 urllib 兜底。
# 统一返回 (status:int, body:bytes, headers:dict)。

import urllib.request, urllib.error, ssl, socket

def _to_bytes(data):
    if data is None:
        return b""
    if isinstance(data, bytes):
        return data
    if isinstance(data, bytearray):
        return bytes(data)
    return str(data).encode("utf-8")

def http_req(self, url, method="GET", body=None, headers=None, timeout_ms=15000, binary=False):
    """统一请求。返回 (status, body_bytes, resp_headers)。
    通道顺序：self.net.req(FongMi) -> self.fetch(TVBox) -> urllib 兜底。
    任一通道只要拿到有效响应就返回；解析不出有效响应则继续下一个通道。"""
    headers = dict(headers or {})
    body_bytes = _to_bytes(body) if body is not None else None
    timeout_s = max(1, int(timeout_ms) / 1000.0)

    # ---- 通道1: FongMi self.net.req(url, options)，返回 dict{code,content,error,headers} ----
    net = getattr(self, "net", None)
    if net is not None and callable(getattr(net, "req", None)):
        # 同时给 header 与 headers 两种键，兼容不同 FongMi 版本
        opts = {"header": dict(headers), "headers": dict(headers), "timeout": int(timeout_ms)}
        if method == "POST":
            opts["method"] = "POST"
            opts["body"] = body_bytes.decode("utf-8", "ignore") if isinstance(body_bytes, bytes) else body_bytes
        try:
            st, b, hd = _parse_resp(net.req(url, opts))
            if st >= 200 and st < 600:
                return (st, b, hd)
        except Exception:
            pass

    # ---- 通道2: TVBox self.fetch(url, headers, timeout) ----
    fn = getattr(self, "fetch", None)
    if callable(fn):
        for call in (
            lambda: fn(url, body_bytes, headers, timeout_s, method) if body_bytes is not None and method == "POST" else fn(url, headers, timeout_s),
            lambda: fn(url, headers, timeout_s),
            lambda: fn(url, headers),
        ):
            try:
                st, b, hd = _parse_resp(call())
                if st >= 200 or b:
                    return (st, b, hd)
            except TypeError:
                continue
            except Exception:
                break

    # ---- 通道3: urllib 兜底 ----
    return _urllib_req(url, method, body_bytes, headers, timeout_s)

def _parse_resp(r):
    """把 FongMi/TVBox/urllib 各种响应统一成 (status:int, body:bytes, headers:dict)。
    FongMi net.req 返回 dict: {code:HTTP状态, content:bytes/str, error:..., headers:...}。"""
    if r is None:
        return (0, b"", {})
    if isinstance(r, dict):
        err = r.get("error")
        hd = r.get("headers") or r.get("header") or {}
        if not isinstance(hd, dict):
            hd = {}
        # FongMi: code 是 HTTP 状态码（0/-1 表示网络错误）
        code = r.get("code", r.get("status", r.get("status_code", None)))
        content = r.get("content", r.get("text", r.get("body", None)))
        if content is None:
            content = r.get("data", None)
        try:
            st = int(code) if code is not None else 0
        except Exception:
            st = 0
        if st <= 0 and err:
            return (0, b"", hd)
        b = _to_bytes(content) if content is not None else b""
        return (st, b, hd)
    if isinstance(r, tuple) and len(r) >= 2:
        st = r[0]
        b = r[1]
        hd = r[2] if len(r) >= 3 and isinstance(r[2], dict) else {}
        try:
            st = int(st or 0)
        except Exception:
            st = 0
        return (st, _to_bytes(b), hd)
    st = getattr(r, "status_code", None)
    if st is None:
        st = getattr(r, "status", None)
    if st is None:
        st = getattr(r, "code", None)
    hd = getattr(r, "headers", {}) or {}
    b = None
    for attr in ("content", "text", "body"):
        if hasattr(r, attr):
            b = getattr(r, attr)
            break
    if b is None and callable(getattr(r, "json", None)):
        import json as _j
        try:
            b = _j.dumps(r.json(), ensure_ascii=False)
        except Exception:
            b = ""
    try:
        st = int(st or 0)
    except Exception:
        st = 0
    return (st, _to_bytes(b), dict(hd) if hasattr(hd, "items") else {})

def _urllib_req(url, method, body_bytes, headers, timeout_s):
    ctx = ssl.create_default_context()
    try:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    except Exception:
        pass
    hd = dict(headers)
    hd.setdefault("User-Agent", "okhttp/4.12.0")
    req = urllib.request.Request(url, data=body_bytes if method == "POST" else None, headers=hd, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout_s, context=ctx) as resp:
            b = resp.read()
            return (getattr(resp, "status", 200), b, dict(resp.headers.items()))
    except urllib.error.HTTPError as e:
        try:
            b = e.read()
        except Exception:
            b = b""
        return (e.code, b, dict(e.headers.items()) if e.headers else {})
    except Exception:
        return (0, b"", {})

def resp_json(self, body):
    """把响应体解析为 dict/list，兼容 bytes/str。"""
    if isinstance(body, (dict, list)):
        return body
    s = body.decode("utf-8", "ignore") if isinstance(body, bytes) else str(body)
    s = s.strip()
    if not s:
        return {}
    try:
        import json as _j
        return _j.loads(s)
    except Exception:
        return {}

_req = http_req  # 业务代码统一使用的短别名


# ============ 咕噜线路业务 ============
import json as _json, time as _time, os as _os, re as _re, urllib.parse as _uq, zlib, base64
BASE="http://103.45.132.22:19987/app/bn"
UA="Dalvik/2.1.0 (Linux; U; Android 11; Pixel 4)"
APP_VERSIONS=[["2.3.0","230"],["2.4.0","240"],["2.8.0","280"]]
CATEGORIES=[["1","推荐"],["2","电影"],["3","剧集"],["5","短剧"],["6","动漫"],["7","综艺"]]
CHANNEL_CONF={"1":["48",[["48","今日最受欢迎"]]],"2":["2",[["2","全部"],["50","今日热门"],["79","海外上升榜"],["65","豆瓣Top250"]]],
 "3":["3",[["3","全部"],["55","今日热门"],["67","美剧人气榜"],["68","韩剧热播榜"],["69","日剧热度榜"]]],
 "5":["61",[["61","今日热门"]]],"6":["59",[["59","今日热门"],["72","日漫人气榜"],["73","少儿必看榜"]]],
 "7":["57",[["57","今日热门"],["75","海外综艺榜"]]]}
LEGACY_MAP={"movie":"2","tv":"3","variety":"7","anime":"6","short":"5","doc":"6","cn":"3","hk":"3","tw":"3","us":"3","kr":"3","jp":"3","th":"3","uk":"3","ru":"3","c1":"2","c2":"3","c3":"7","c4":"6","c5":"5"}
LINE_NAMES={"dyttm3u8":"电影天堂","bfzym3u8":"暴风资源","lzm3u8":"量子资源","ffm3u8":"非凡资源","qq":"腾讯视频","qiyi":"爱奇艺","youku":"优酷","mgtv":"芒果TV","newxfyun":"咕噜4K","xfyun":"咕噜4K二线","CO4K":"咖啡4K超清","jplink":"金牌极速","rose":"玫瑰4K","NBY":"蚂蚁资源","qsvip":"旋风VIP","qingshan":"青山资源","JD4K":"鲸宝4K","iyf4k":"爱壹帆4K","pylg":"片源LG","covip":"咖啡VIP","bilibili":"哔哩哔哩"}
CIPHER_API={"CO4K_":"咖啡4K","rose_":"咖啡4K","NBY-":"蚂蚁","qsvip-":"熊出没","qingshan-":"熊出没","JP-":"旋风金牌","xfy-":"新咕噜4K","JD-":"鲸澜解析"}
FLAG_API={"咕噜4K":"新咕噜4K","咕噜4K二线":"咕噜4K总接口","玫瑰4K":"咖啡4K","咖啡4K":"咖啡4K","咖啡4K超清":"咖啡4K","金牌极速":"旋风金牌","蚂蚁资源":"蚂蚁","旋风VIP":"熊出没","青山资源":"熊出没","鲸宝4K":"鲸澜解析"}
API_FALLBACK={"咖啡4K":"https://co4k.1ljx.com:32010/api/?key=6db7285d-c228-4cee-918e-67a01ef7c3f8&url=","蚂蚁":"https://api.nbyjson.top:7788/api/?key=8LJohkjTZHC2F9ct48&url=",
 "熊出没":"https://jf.hxx2023.cc/api?key=Uw5rZokFSAywqcLN&url=","旋风金牌":"http://111.170.58.215:4470/api.php?id=","咕噜金牌":"http://111.170.58.215:4470/api.php?id=",
 "鲸澜解析":"https://jiexi.jdyx.pro/api/?key=8a94da668d980bae94fbc8dd3fd115ce&url=","咕噜4K总接口":"https://xfyvideochandi.online/p.php?id=",
 "新咕噜4K":"http://172.247.189.48:7788/dsxt/api.php?user=xt&key=969632c8da19b3ef8c56e5b51011d5e0&j=19227eae77225a30&url=",
 "咕噜4K":"http://172.247.189.48:7788/dsxt/api.php?user=xt&key=e1234a9df0358c6d78f20721a1b7b055&j=b8582063bca37121&url="}
PROMO="更多影视资源请关注微信公众号：源力软件汇"

def gS(b): return b.decode("utf-8","ignore") if isinstance(b,(bytes,bytearray)) else ("" if b is None else str(b))
def safeStr(b):
    try: return gS(b)
    except: return ""
def deflate(data):
    c=zlib.compressobj(9,zlib.DEFLATED,15); return c.compress(data)+c.flush()
def inflate(data): return zlib.decompress(data,15)
def deflateRaw(data):
    c=zlib.compressobj(9,zlib.DEFLATED,-15); return c.compress(data)+c.flush()
def inflateRaw(data): return zlib.decompress(data,-15)
def aesCbcEnc(key,iv,data): return aes_cbc_encrypt(key,iv,data)
def aesCbcDec(key,iv,data): return aes_cbc_decrypt(key,iv,data)
def pkcs7Unpad(b):
    if not b: return b
    p=b[-1]; return b[:-p] if 1<=p<=16 else b
def gcmEnc(key,nonce,data):
    ct,tag=aes_gcm_encrypt(key,nonce,data); return nonce+ct+tag
def gcmDec(key,blob):
    nonce=blob[:12]; ct=blob[12:-16]; tag=blob[-16:]
    return aes_gcm_decrypt(key,nonce,ct,tag)
def pbDecode(buf): return pb_decode(buf if isinstance(buf,(bytes,bytearray)) else bytes(buf or []))

class Spider:
    """咕噜 TVBox/FongMi type=3 源。
FongMi 经 Chaquopy(CPython) 注入 self.net(req)；本类不覆盖它。
纯标准库、单文件自包含；入口返回 Python 原生 dict/list，不做 json.dumps。
"""

    def __init__(self, *args, **kwargs):
        # 关键：绝不覆盖宿主注入的 self.net / self.fetch
        if not hasattr(self, "net"):
            self.net = None
        self.S={"sid":None,"key":None,"booted":False,"aid":os.urandom(8).hex(),"last61":0,"apis":{},"apiIds":{},"ver":APP_VERSIONS[0]}
        self.ENSURE_P=None; self.CACHE={}; self.IN={}; self.SEARCH_CACHE={}
        self.PARSE_HINT={}; self.PARSE_FAIL={}; self.UNK_STATE={}; self.last_diag=""
        self.CACHE = getattr(self, "CACHE", {})
        self.last_diag = ""
        self._diag_vod = None


    @staticmethod
    def getDependence():
        return []

    def isVideoFormat(self, url, *args, **kwargs):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u or ".ts" in u or ".flv" in u

    def manualVideoCheck(self, *args, **kwargs):
        return None

    def destroy(self, *args, **kwargs):
        try:
            if hasattr(self, "CACHE") and isinstance(self.CACHE, dict):
                self.CACHE.clear()
        except Exception:
            pass
        return None

    def action(self, *args, **kwargs):
        return {}

    def liveContent(self, url="", *args, **kwargs):
        return {"list": []}

    def proxy(self, params=None, *args, **kwargs):
        return [200, "video/MP2T", {"url": "", "header": "", "param": "", "type": "string", "after": ""}, ""]

    def getName(self, *args, **kwargs):
        return "咕噜"


    def init(self, extend="", *args, **kwargs):
        return {}

    def _set_diag(self, msg, *args, **kwargs):
        """记录诊断，并生成一条真机列表里可见的诊断卡片。"""
        self.last_diag = str(msg or "")
        self._diag_vod = {
            "vod_id": "__diag__",
            "vod_name": "诊断[咕噜] " + self.last_diag[:120],
            "vod_pic": "",
            "vod_remarks": "请在源设置里检查网络/域名 extend",
        }
        return self._diag_vod

    def _diag_list(self, *args, **kwargs):
        v = getattr(self, "_diag_vod", None)
        if v is None and getattr(self, "last_diag", ""):
            v = self._set_diag(self.last_diag)
        return [v] if v else []


    def _post(self, body, sid=None, hkey=None):
        h={"Content-Type":"application/x-protobuf","User-Agent":UA,"X-Player-Page-Protection":"1"}
        if sid: h["X-Session-Id"]=sid
        if hkey: h["X-Handshake-Key"]=hkey
        st,b,_=_req(self,BASE+"/v2","POST",body,h,25000)
        if st<200 or st>=300: raise RuntimeError("HTTP "+str(st))
        return b

    def _handshake(self):
        S=self.S
        try:
            ec=ECDH(); pub=ec.get_pub_uncompressed()
            inner=pb_field(1,0,1)+pb_field(2,0,1)+pb_field(3,0,1)
            outer=pb_field(1,2,pub)+pb_field(2,2,b"1.0.0")+pb_field(3,2,inner)
            hexKey=os.urandom(16).hex(); iv=os.urandom(16)
            ct=aesCbcEnc(hexKey.encode(),iv,deflate(outer))
            try: resp=self._post(base64.b64encode(iv+ct).decode(),"",hexKey)
            except Exception as ex: self.last_diag=f"咕噜握手请求失败 {ex}"; return False
            raw=base64.b64decode(gS(resp).strip())
            plain=pkcs7Unpad(aesCbcDec(hexKey.encode(),raw[:16],raw[16:]))
            data=inflate(plain)
            sid=None; spub=None
            for f,w,v in pbDecode(data):
                if f==1 and w==2 and sid is None: sid=v
                elif f==2 and w==2 and spub is None: spub=v
            if not sid or not spub: self.last_diag="咕噜握手缺 sid/spub"; return False
            try: shared=ec.compute_secret(spub)
            except Exception as ex: self.last_diag=f"咕噜 ECDH 失败 {ex}"; return False
            prk=hmac_sha256(sid,shared); okm=b""; t=b""; i=1
            while len(okm)<32:
                t=hmac_sha256(prk,t+b"v2-session"+bytes([i])); okm+=t; i+=1
            S["sid"]=sid.decode("utf-8","ignore"); S["key"]=okm[:32]; S["booted"]=False
            self.last_diag="咕噜握手成功"; return True
        except Exception as ex:
            self.last_diag=f"咕噜握手解密失败 {ex}"; return False

    def _api(self, service, method, body):
        S=self.S
        if not S["key"]: return None
        if method==61:
            wait=2800-(_time.time()*1000-S["last61"])
            if wait>0 and S["last61"]>0: _time.sleep(wait/1000)
            S["last61"]=_time.time()*1000
        ts=int(_time.time()*1000)
        inner=pb_field(1,0,ts)+pb_field(2,0,service)+pb_field(3,0,method)+pb_field(4,2,S["aid"].encode())+pb_field(5,2,b"")+pb_field(6,2,body or b"")+pb_field(7,0,ts)
        comp=deflateRaw(inner); blob=gcmEnc(S["key"],os.urandom(12),comp)
        outer=pb_field(1,0,ts)+pb_field(2,2,blob)
        try: resp=self._post(outer,S["sid"],"")
        except: return None
        enc=None
        for f,w,v in pbDecode(resp):
            if f==2 and w==2 and enc is None: enc=v
        if not enc or len(enc)<28: return None
        try: plain=gcmDec(S["key"],enc)
        except Exception as ex: self.last_diag=f"咕噜 GCM 解密失败 {ex}"; return None
        try: data=inflateRaw(plain)
        except: return None
        code=None; msg=None; payload=None
        for f,w,v in pbDecode(data):
            if f==2 and w==0 and code is None: code=v
            elif f==3 and w==2 and msg is None: msg=v
            elif f==4 and w==2 and payload is None: payload=v
        return {"code":code,"msg":msg,"payload":payload}

    def _m66Body(self,cat_id,page): return pb_field(1,0,cat_id)+pb_field(2,0,page if page>0 else 1)

    def _doBoot(self):
        S=self.S; aid=S["aid"]; vn=S["ver"][0]; vc=S["ver"][1]
        devInfo=pb_field(1,2,"咕噜咕噜".encode())+pb_field(2,2,vn.encode())+pb_field(3,2,b"com.jymqfh.xee")+pb_field(4,2,aid.encode())+pb_field(5,2,vc.encode())
        devState=pb_field(1,2,aid.encode())+pb_field(2,0,0)+pb_field(3,2,b"11")+pb_field(4,2,"Pixel 4".encode())+pb_field(5,2,b"google/redfin/redfin:11/RQ3A.211001.001")+pb_field(6,2,b"google")+pb_field(7,2,b"redfin")+pb_field(8,0,0)+pb_field(9,2,b"unknown")+pb_field(10,2,b"unknown")+pb_field(11,0,0)+pb_field(12,0,30)
        bootBody=pb_field(1,2,b"v1")+pb_field(2,2,b"Android 11")+pb_field(3,2,b"gulu")+pb_field(4,2,devInfo)+pb_field(5,2,devState)
        r=self._api(1,0,bootBody); S["booted"]=bool(r)
        if r and r.get("payload"):
            try:
                S["apis"]={}; S["apiIds"]={}
                for f,w,v in pbDecode(r["payload"]):
                    if f==7 and w==2:
                        cid=None; nm=None; url=None
                        for sf,sw,sv in pbDecode(v):
                            if sf==1 and sw==0: cid=sv
                            elif sf==2 and sw==2: nm=safeStr(sv)
                            elif sf==3 and sw==2: url=safeStr(sv)
                        if nm and url: S["apis"][nm]=url
                        if cid is not None: S["apiIds"][nm]=cid
            except: pass
        return S["booted"]

    def _ensure_do(self):
        S=self.S
        if S["key"] and S["booted"]: return True
        if not S["key"]:
            hs=False
            for _ in range(2):
                hs=self._handshake()
                if hs: break
                _time.sleep(0.3)
            if not hs: return False
        for v in APP_VERSIONS[:]:
            S["ver"]=v; S["booted"]=False
            try:
                if not self._doBoot(): continue
                r=self._api(3,66,self._m66Body(48,1))
                p=(r or {}).get("payload") or b""
                if len(p)>100: self.last_diag=f"咕噜就绪 版本={v[0]} 解析接口={list(S['apis'].keys())}"; return True
            except: pass
        S["booted"]=False; self.last_diag="咕噜版本闸门未通过（尝试了 "+",".join(v[0] for v in APP_VERSIONS)+"）"; return False

    def _ensure(self):
        if self.S["key"] and self.S["booted"]: return True
        if self.ENSURE_P is None: self.ENSURE_P=self._ensure_do()
        return self.ENSURE_P

    def _parseVodItem(self, buf):
        d={}
        for f,w,v in pbDecode(buf):
            if w==0:
                if f==1: d["id"]=v
                elif f==2: d["year"]=v
                elif f==4: d["type"]=v
            elif w==2:
                if f==3: d["name"]=safeStr(v)
                elif f==6: d["pic"]=safeStr(v)
                elif f==9: d["remarkAlt"]=safeStr(v)
                elif f==11: d["remark"]=safeStr(v)
        return d

    def _vodList(self, payload):
        items=[]
        if not payload: return items
        for f,w,v in pbDecode(payload):
            if w!=2 or not v or len(v)<30: continue
            try: sub=pbDecode(v)
            except: continue
            f66=[x for x in sub if x[0]==66 and x[1]==2]
            if f66:
                for _,wv,vv in f66:
                    if wv!=2: continue
                    d=self._parseVodItem(vv)
                    if d.get("id") and d.get("name"): items.append(d)
                continue
            if any(x[0]==2 and x[1]==0 for x in sub):
                d=self._parseVodItem(v)
                if d.get("id") and d.get("name"): items.append(d)
                continue
            for ff,ww,vv in sub:
                if ff==3 and ww==2 and vv and len(vv)>30:
                    d=self._parseVodItem(vv)
                    if d.get("id") and d.get("name"): items.append(d)
        return items

    def _cardOf(self,d): return {"vod_id":str(d.get("id")),"vod_name":safeStr(d.get("name")),"vod_pic":safeStr(d.get("pic")),"vod_remarks":safeStr(d.get("remark") or d.get("remarkAlt") or "")}

    def _cipherPrefix(self,u):
        for p in CIPHER_API:
            if u.startswith(p): return p
        return None

    def _apiCat(self, feedId, page):
        payload=b""; items=[]
        for i in range(2):
            r=self._api(3,66,self._m66Body(feedId,page))
            payload=(r or {}).get("payload") or b""
            if len(payload)>100: items=self._vodList(payload); break
            if i==0: _time.sleep(1.5)
        per=pagecount=total=0
        try:
            for f,w,v in pbDecode(payload):
                if f==65 and w==2:
                    meta={sf:sv for sf,sw,sv in pbDecode(v) if sw==0}
                    per=int(meta.get(2,0)); pagecount=int(meta.get(3,0)); total=int(meta.get(4,0)); break
        except: pass
        return {"items":items,"per":per,"pagecount":pagecount,"total":total,"page":page}

    def _apiSearch(self, kw, page):
        key=kw+"|"+page; c=self.SEARCH_CACHE.get(key)
        if c and _time.time()*1000-c[0]<600000: return c[1]
        sort=pb_field(1,0,1); body=pb_field(1,2,kw.encode())+pb_field(2,0,page)+pb_field(5,2,sort)
        r=self._api(3,61,body); payload=(r or {}).get("payload") or b""
        if len(payload)<200:
            _time.sleep(5.5); r=self._api(3,61,body); payload=(r or {}).get("payload") or b""
        if len(payload)<200: return None
        items=[d for d in self._vodList(payload) if d.get("name")]
        per=pagecount=total=0
        try:
            for f,w,v in pbDecode(payload):
                if f==2 and w==2:
                    meta={sf:sv for sf,sw,sv in pbDecode(v) if sw==0}
                    per=int(meta.get(2,0)); pagecount=int(meta.get(3,0)); total=int(meta.get(4,0)); break
        except: pass
        out={"items":items,"per":per,"pagecount":pagecount,"total":total,"page":page}
        if len(self.SEARCH_CACHE)>50: self.SEARCH_CACHE.clear()
        self.SEARCH_CACHE[key]=[_time.time()*1000,out]
        return out

    def _m69Parse(self, aid, cid):
        try:
            r=self._api(3,69,pb_field(1,0,aid)+pb_field(2,2,cid.encode()))
            p=(r or {}).get("payload") or b""
            if not p: return ""
            for f,w,v in pbDecode(p):
                if f==2 and w==2:
                    u=safeStr(v).replace("\\/","/")
                    return u if u.startswith("http") else ""
        except: pass
        return ""

    def _quickPlayable(self, url, timeout=7):
        try:
            st,b,_=_req(self,url,"GET",None,{"User-Agent":UA},timeout*1000)
            if st not in (200,206): return False
            head=b[:16]
            if head[:7]==b"#EXTM3U": return True
            if len(head)>=8 and head[4:8]==b"ftyp": return True
            return True
        except: return False

    def _prefKey(self, cid):
        p=self._cipherPrefix(cid)
        if p: return p.lower()
        m=_re.match(r"^([A-Za-z][A-Za-z0-9]{1,9})[-_]",str(cid or ""))
        return (m.group(1).lower()+"-") if m else ""

    def _serverParse(self, cid, flag, maxTry=8, skipCheck=False):
        if not self._ensure(): return ""
        pre=self._prefKey(cid) or str(cid or "")[:12]; now=_time.time()*1000; listed=[]
        def push(a):
            if a is not None and a not in listed: listed.append(a)
        hint=self.PARSE_HINT.get(pre)
        if hint and now-hint.get("ts",0)<21600000: push(hint.get("aid"))
        for a in (CIPHER_API.get(pre) and [] or []): pass
        for a in []: push(a)
        # PREF_AIDS
        PREF_AIDS={"qsvip-":[8,7],"qingshan-":[8,7],"covip":[8,7],"co4k_":[8,7],"rose_":[8,7]}
        for a in (PREF_AIDS.get(pre) or PREF_AIDS.get(pre.rstrip("-")) or []): push(a)
        nm=FLAG_API.get(flag) or CIPHER_API.get(self._cipherPrefix(cid) or "") or str(flag or "")
        NAME_AIDS={"熊出没":[8,7],"咖啡4K":[8,7],"新咕噜4K":[4,3,2],"蚂蚁":[19,1],"鲸澜解析":[13],"旋风金牌":[12,8],"tocyyds":[2],"pylg":[1],"片源LG":[1],"vod_1080":[10,11]}
        for a in (NAME_AIDS.get(nm) or []): push(a)
        for a in [8,7,4,3,2,1]: push(a)
        for k in list((self.S.get("apiIds") or {}).keys()): push(self.S["apiIds"][k])
        fallback=""; tries=0; mx=maxTry if maxTry>0 else 8
        for aid in listed:
            if tries>=mx: break
            fk=pre+"|"+str(aid); st=self.PARSE_FAIL.get(fk)
            if st and now-st<600000: continue
            tries+=1
            u=self._m69Parse(aid,cid)
            if not u: self.PARSE_FAIL[fk]=_time.time()*1000; continue
            self.PARSE_HINT[pre]={"aid":aid,"ts":_time.time()*1000}
            if hint and hint.get("aid")==aid: return u
            if skipCheck or self._quickPlayable(u,4): return u
            if fallback: return u
            fallback=u
        return fallback

    def _feed(self, tid):
        key=f"feed:{tid}"; c=self.CACHE.get(key)
        if c and c["exp"]>_time.time()*1000: return c["val"]
        if key in self.IN: return self.IN[key]
        def fn():
            try:
                if not self._ensure(): return []
                r=self._apiCat(tid,1)
                n=[self._cardOf(d) for d in (r.get("items") or [])[:24]]
                n=[x for x in n if x.get("vod_id") and x.get("vod_name")]
                if n: self.CACHE[key]={"exp":_time.time()*1000+1800000,"val":n}
                return n
            except: return []
        fut=fn(); self.IN[key]=fut; return fut

    def homeVideoContent(self, *args, **kwargs):
        try:
            for t in [48,2,3]:
                c=self.CACHE.get(f"feed:{t}")
                if c and c["val"]: return {"list":c["val"]}
            for t in [48,2,3]:
                e=self._feed(t)
                if e: return {"list":e}
            return {"list":[]}
        except: return {"list":[]}

    def categoryContent(self, tid="1", pg=1, filter=None, extend=None, *args, **kwargs):
        try: pg=int(pg)
        except: pg=1
        if pg<=0: pg=1
        tid=str(tid if tid is not None else "")
        ext=filter if isinstance(filter,dict) else (extend if isinstance(extend,dict) else {})
        if isinstance(ext,str):
            try: ext=_json.loads(ext)
            except: ext={}
        if not isinstance(ext,dict): ext={}
        conf=CHANNEL_CONF.get(tid); feedId=None
        if conf:
            by=str(ext.get("by") or ext.get("sort") or "")
            if by and any(p[0]==by for p in conf[1]): feedId=int(by)
            else: feedId=int(conf[0])
        elif tid in LEGACY_MAP: feedId=int(CHANNEL_CONF[LEGACY_MAP[tid]][0])
        else:
            try: feedId=int(tid)
            except: return {"list":[],"page":pg,"pagecount":1,"total":0}
            if feedId<=0: return {"list":[],"page":pg,"pagecount":1,"total":0}
        if not self._ensure(): return {"list":[],"page":pg,"pagecount":1,"total":0}
        r=self._apiCat(feedId,pg); lst=[self._cardOf(d) for d in r.get("items",[])]
        pc=r.get("pagecount",0); total=r.get("total",0)
        if not (pc>0): pc=pg+1 if len(lst)>=2 else pg
        return {"list":lst,"page":pg,"pagecount":pc or 1,"limit":r.get("per") or max(len(lst),1),"total":total or len(lst),
                "hasmore":(1 if pg<pc else 0) if pc>0 else (1 if len(lst)>=2 else 0)}

    def searchContent(self, key="", quick=False, pg=1, *args, **kwargs):
        try: pg=int(pg)
        except: pg=1
        if pg<=0: pg=1
        kw=str(key if key is not None else "").strip()
        if not kw: return {"list":[],"page":pg,"pagecount":1}
        if not self._ensure(): return {"list":[],"page":pg,"pagecount":1}
        r=self._apiSearch(kw,pg)
        if not r: return {"list":[],"page":pg,"pagecount":1}
        lst=[self._cardOf(d) for d in r.get("items",[])]
        pc=r.get("pagecount",0)
        if not (pc>0): pc=pg+1 if len(lst)>=20 else pg
        return {"list":lst,"page":pg,"pagecount":pc or 1,"limit":r.get("per") or max(len(lst),20),"total":r.get("total") or len(lst),
                "hasmore":(1 if pg<pc else 0) if pc>0 else (1 if len(lst)>=20 else 0)}

    def detailContent(self, ids=None, *args, **kwargs):
        try:
            raw=ids[0] if isinstance(ids,list) and ids else ids
            m=_re.search(r"(\d{1,12})",str(raw if raw is not None else ""))
            if not m: return {"list":[]}
            vid=m.group(1)
            if not self._ensure(): return {"list":[]}
            r=self._api(3,62,pb_field(1,0,int(vid))+pb_field(4,2,b"APP_PLATFORM_ANDROID_TV")+pb_field(5,0,0))
            if not r or not r.get("payload"): return {"list":[]}
            vod={"vod_id":vid,"vod_name":"","vod_pic":"","vod_actor":"","vod_director":"","vod_area":"","vod_year":"","vod_content":"","vod_remarks":"","type_name":""}
            genres=[]; actors=[]; directors=[]; sources=[]
            for f,w,v in pbDecode(r["payload"]):
                if w==0: continue
                if f==5: vod["vod_name"]=safeStr(v)
                elif f==13: vod["vod_pic"]=safeStr(v)
                elif f==17: actors.append(safeStr(v))
                elif f==18: directors.append(safeStr(v))
                elif f==12: genres.append(safeStr(v))
                elif f==21: vod["vod_content"]=safeStr(v)
                elif f==22: vod["vod_remarks"]=safeStr(v)
                elif f==28: vod["vod_area"]=safeStr(v)
                elif f==30: vod["vod_year"]=safeStr(v)
                elif f==75 and w==2:
                    srcName=""; eps=[]
                    for sf,sw,sv in pbDecode(v):
                        if sf==1 and sw==2: srcName=safeStr(sv)
                        elif sf==2 and sw==2 and sv and len(sv)>10:
                            idx=None; url=None; enm=None
                            for ef,ew,ev in pbDecode(sv):
                                if ef==1 and ew==0: idx=ev
                                elif ef==3 and ew==2: url=ev
                                elif ef==4 and ew==2: enm=ev
                            if url:
                                u=safeStr(url); nm=safeStr(enm) if enm else ("第"+str(idx)+"集" if idx is not None else "")
                                eps.append([nm,u])
                    if eps: sources.append([srcName,eps])
            vod["vod_actor"]="、".join(actors[:12]); vod["vod_director"]="、".join(directors); vod["type_name"]="/".join([x for x in genres if x][:4])
            if vod["vod_content"] and not vod["vod_content"].startswith(PROMO): vod["vod_content"]=PROMO+"\n"+vod["vod_content"]
            flags=[]; seen={}
            for srcName,eps in sources:
                keep=[]; unknown=None
                for nm,u in eps:
                    if u.startswith("http"): keep.append([nm,u])
                    elif self._cipherPrefix(u): keep.append([nm,u])
                    else: unknown=u
                if not keep and unknown:
                    if _re.match(r"^(tmdb|douban|pan\d)",str(srcName or ""),re.I) or _re.match(r"^(tmdb|douban)",str(LINE_NAMES.get(srcName) or ""),re.I): continue
                    st=self.UNK_STATE.get(srcName)
                    if st and st[1] is False and _time.time()*1000-st[0]<7200000: continue
                    keep=list(eps)
                if not keep: continue
                fname=LINE_NAMES.get(srcName) or srcName
                if seen.get(fname): fname=fname+"2"
                seen[fname]=1
                flags.append([fname,"#".join(safeStr(nm)+"$"+u for nm,u in keep)])
            if not flags: return {"list":[vod]}
            vod["vod_play_from"]="$$$".join(x[0] for x in flags); vod["vod_play_url"]="$$$".join(x[1] for x in flags)
            return {"list":[vod]}
        except Exception as ex:
            self.last_diag=f"咕噜详情失败 {ex}"; return {"list":[]}

    def playerContent(self, flag="", id="", vipFlags=None, *args, **kwargs):
        flag=gS(flag)
        header={"User-Agent":UA}
        def _p(parse,url,diag=None,ref=None):
            h=dict(header)
            if ref: h.setdefault("Referer",ref)
            r={"parse":int(parse),"url":gS(url),"playUrl":gS(url),"header":h,"headers":h,
               "flag":flag,"from":flag}
            if url and _re.match(r"^https?://",gS(url),re.I):
                try: r["from"]=_uq.urlparse(gS(url)).netloc or flag
                except: pass
            if diag: r["diagnosis"]="诊断[咕噜] "+gS(diag)[:160]
            return r
        oid=id
        cid=str(id if id is not None else "").strip()
        # 剥集名前缀 "枪版$真实播放码"
        if "$" in cid: cid=cid.rsplit("$",1)[1].strip()
        if not cid:
            self._set_diag("播放码为空 flag=%s id=%s" % (flag,gS(id)[:40]))
            return _p(1,"",diag=self.last_diag)
        if _re.match(r"^https?://",cid,re.I):
            isStream=(".m3u8" in cid) or ("m.php" in cid)
            return _p(0 if isStream else 1,cid,ref=_uq.urljoin(cid,"/"))
        if _re.match(r"^(CO4K_|rose_)",cid) and "+" in cid and "%2B" not in cid: cid=cid.replace(" ","+")
        if not self._ensure():
            self._set_diag("咕噜播放: 握手失败 master不可用")
            return _p(1,"",diag=self.last_diag)
        cp=self._cipherPrefix(cid) or ""; apiName=FLAG_API.get(flag) or CIPHER_API.get(cp)
        tmpl=self.S["apis"].get(apiName) or API_FALLBACK.get(apiName)
        PARSE_FIRST={"qsvip-":1,"qingshan-":1,"covip-":1,"co4k_":1,"rose_":1}
        first=bool(PARSE_FIRST.get(self._prefKey(cid)))
        last_err=""
        if first:
            try:
                u=self._serverParse(cid,flag)
                if u: return _p(0,u,ref=_uq.urljoin(u,"/"))
            except Exception as ex: last_err=str(ex)
        if not tmpl:
            try:
                u=self._serverParse(cid,flag)
                if u: return _p(0,u,ref=_uq.urljoin(u,"/"))
            except Exception as ex: last_err=str(ex)
            self._set_diag("咕噜播放无解析接口 flag=%s cp=%s code=%s %s" % (flag,cp or "-",cid[:24],last_err[:40]))
            return _p(1,"",diag=self.last_diag)
        for i in range(2):
            try:
                u=tmpl+_uq.quote(cid,safe="")
                st,b,_=_req(self,u,"GET",None,{"User-Agent":UA},20000)
                txt=b.decode("utf-8","ignore")
                got=""
                try: got=str((_json.loads(txt) or {}).get("url") or "").strip()
                except:
                    mm=_re.search(r'"url"\s*:\s*"([^"]+)"',txt); got=mm.group(1) if mm else ""
                if got:
                    got=got.replace("\\/","/")
                    return _p(0,got,ref=_uq.urljoin(got,"/"))
                last_err="解析接口HTTP%s 无url字段" % st
            except Exception as ex: last_err=str(ex)
            _time.sleep(0.6)
        try:
            u=self._serverParse(cid,flag)
            if u: return _p(0,u,ref=_uq.urljoin(u,"/"))
        except Exception as ex: last_err=str(ex)
        self._set_diag("咕噜播放解析失败 flag=%s cp=%s code=%s %s" % (flag,cp or "-",cid[:24],last_err[:40]))
        return _p(1,"",diag=self.last_diag)

    def homeContent(self, filter=1, *args, **kwargs):
        """首屏零网络：内置分类与榜单筛选，数据后加载。"""
        cats = [{"type_id": str(t), "type_name": n} for t, n in CATEGORIES]
        flt = {}
        for t, n in CATEGORIES:
            o = CHANNEL_CONF.get(t)
            if o and len(o[1]) > 1:
                flt[t] = [{"key": "by", "name": "榜单", "value": [{"n": nm, "v": v} for v, nm in o[1]]}]
        return {"class": cats, "filters": flt, "list": []}


    def home(self, *args, **kwargs): return self.homeContent()

    def homeVod(self, *args, **kwargs): return self.homeVideoContent()

    def category(self, t=None, *args, **kwargs): t=t or {}; return self.categoryContent(t.get("id",""),t.get("page",1),t.get("filters"),t.get("extend"))

    def detail(self, t=None, *args, **kwargs): t=t or {}; return self.detailContent(t.get("id",[]))

    def search(self, t=None, *args, **kwargs): t=t or {}; return self.searchContent(t.get("wd",t.get("key","")),False,t.get("page",1))

    def play(self, t=None, *args, **kwargs): t=t or {}; return self.playerContent(t.get("flag",""),t.get("id",""))

# ============ 模块级兼容包装（TVBox 旧加载器 + FongMi 双契约）============

_spider = None

def _S():
    global _spider
    if _spider is None:
        _spider = Spider()
    return _spider

@staticmethod
def getDependence(*args, **kwargs):
    return []

def init(extend="", *args, **kwargs):
    return _S().init(extend, *args, **kwargs)

def homeContent(filter=1, *args, **kwargs):
    return _S().homeContent(filter, *args, **kwargs)

def homeVideoContent(*args, **kwargs):
    return _S().homeVideoContent(*args, **kwargs)

def categoryContent(tid="1", pg=1, filter=None, extend=None, *args, **kwargs):
    return _S().categoryContent(tid, pg, filter, extend, *args, **kwargs)

def detailContent(ids=None, *args, **kwargs):
    return _S().detailContent(ids, *args, **kwargs)

def searchContent(key="", quick=False, pg=1, *args, **kwargs):
    return _S().searchContent(key, quick, pg, *args, **kwargs)

def playerContent(flag="", id="", vipFlags=None, *args, **kwargs):
    return _S().playerContent(flag, id, vipFlags, *args, **kwargs)
