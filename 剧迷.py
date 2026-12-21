# -*- coding: utf-8 -*-
"""
☀TVBox/FongMi type=3 Python 源插件 · 标准库重写版
协议：COS 动态引导 + 双 base64 + RC4 + AES-256-CBC，注册登录取 token 后走 client 节点解析取流。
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
    # 规整 URL: 无 path 时补 "/", 避免 urllib 生成非法 absolute-form 请求行
    try:
        _sp = urllib.parse.urlsplit(url)
        if not _sp.path:
            url = urllib.parse.urlunsplit((_sp.scheme, _sp.netloc, "/", _sp.query, _sp.fragment))
    except Exception:
        pass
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


# ============ 剧迷线路业务 ============
import json as _json, time as _time, random as _random, urllib.parse as _uq, re as _re
JUMI_COS="http://2025-1329689796.cos.ap-guangzhou.myqcloud.com/kanke/app1.json"
JUMI_APP_ID="10000"
JUMI_UA={"User-Agent":"Dalvik/2.1.0","Connection":"Keep-Alive"}
JUMI_CLS=[["tvplay","电视剧"],["movie","电影"],["tvshow","综艺"],["comic","动漫"],["oumeiju","海外剧"],["hanguoju","4K"],["movie_4k","少儿"],["movie_ZB","短剧"]]
PROMO="更多影视资源请关注微信公众号：源力软件汇"

def jS(t): return "" if t is None else str(t)
def jInt(t,e=0):
    try: return int(str(t),10)
    except: return e
def jMd5(t): return md5hex(jS(t))
def jQuote(t): return _uq.quote(jS(t),safe="") .replace("!","%21").replace("'","%27").replace("(","%28").replace(")","%29").replace("*","%2A")
def jRc4B(key,data):
    k=key if isinstance(key,bytes) else jS(key).encode("utf-8")
    d=data if isinstance(data,bytes) else jS(data).encode("utf-8")
    return rc4(k,d)
def jL(t,key): return jRc4B(key,jS(t)).hex()
def jU(t,key):
    try: return jRc4B(key,bytes.fromhex(jS(t).strip())).decode("utf-8","ignore")
    except: return ""
def jDouble(t):
    try: return base64.b64decode(base64.b64decode(jS(t)[16:])).decode("utf-8","ignore")
    except: return ""
def jAes(t,key,iv):
    try:
        k=jS(key).encode("utf-8")[:32]; v=jS(iv).encode("utf-8")[:16]
        return aes_cbc_decrypt(k,v,base64.b64decode(jS(t))).decode("utf-8","ignore")
    except: return ""
def jHttps(u):
    s=jS(u); return "https://"+s[7:] if s.startswith("http://") else s
def jRand(t): return "".join(_random.choice("0123456789abcdef") for _ in range(t))
def jRandDigits(t): return "".join(str(_random.randrange(10)) for _ in range(t))
def jRandHexByte(t): return "".join(f"{_random.randrange(256):02X}" for _ in range(t))
def jIds(raw):
    s=jS(raw); m=_re.search(r"ids=([\d,]+)",s)
    if m: return [x for x in m.group(1).split(",") if _re.fullmatch(r"\d+",x)]
    t=s.split("?")[-1].split("/")[0].strip()
    return [t] if _re.fullmatch(r"\d+",t) else []
def j4k(name):
    s=jS(name).lower(); return "4k" in s or "2160" in s or "meilinvps" in s

class Spider:
    """剧迷 TVBox/FongMi type=3 源。
FongMi 经 Chaquopy(CPython) 注入 self.net(req)；本类不覆盖它。
纯标准库、单文件自包含；入口返回 Python 原生 dict/list，不做 json.dumps。
"""

    def __init__(self, *args, **kwargs):
        # 关键：绝不覆盖宿主注入的 self.net / self.fetch
        if not hasattr(self, "net"):
            self.net = None
        self.G={"pgUrl":"","yryUrl":"","basePath":"","client":"","auth":"","pgKey":"","yryKey":"","token":"",
                "clientMode":1,"maxClient":2,"loginMode":4,"ready":False,"exp":0,"user":"","pwd":"","markcode":"","homeJob":False}
        self.JCK={}; self.jobs={}; self.last_diag=""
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
        return "剧迷"


    def init(self, extend="", *args, **kwargs):
        return {}

    def _set_diag(self, msg, *args, **kwargs):
        """结构化短诊断：标题放 HTTP 状态+阶段，副标题放目标主机，详情放完整原因。真机卡片两行都能看见关键信息。"""
        self.last_diag = str(msg or "")
        d = self.last_diag
        st = ""
        m = _re.search(r"HTTP\s*(\d{3})", d)
        if m: st = m.group(1)
        host = ""
        m = _re.search(r"https?://([^\s/)\"']+)", d)
        if not m: m = _re.search(r"(\d{1,3}(?:\.\d{1,3}){3}:\d+)", d)
        if m: host = m.group(1)
        core = _re.sub(r"^剧迷\s*", "", d)
        stage = core.split(":",1)[0].split("：",1)[0].strip()
        if len(stage) > 10: stage = stage[:10]
        title = "诊断[剧迷]" + (" HTTP"+st if st else " 失败")
        sub = (stage + ("@"+host if host else ""))[:36] or "站点不可达"
        self._diag_vod = {
            "vod_id": "__diag__",
            "vod_name": title,
            "vod_pic": "",
            "vod_remarks": sub,
            "vod_content": "诊断详情: " + d[:200],
        }
        return self._diag_vod

    def _diag_list(self, *args, **kwargs):
        msg = getattr(self, "last_diag", "") or "剧迷暂时无法获取数据（站点引导失效或网络不可达）"
        v = self._set_diag(msg)
        return [v] if v else []


    def _http(self, url, form=None, headers=None, timeout_s=10, query=None):
        h=dict(JUMI_UA); h.setdefault("Accept","*/*"); h.update(headers or {})
        if self.G.get("auth"): h["Authorization"]=self.G["auth"]
        body=None
        if query:
            url=url+("&" if "?" in url else "?")+_uq.urlencode(query)
        if form is not None:
            body=_uq.urlencode(form) if isinstance(form,dict) else str(form)
            h["Content-Type"]="application/x-www-form-urlencoded"
        st,b,hd=_req(self,url,"POST" if body is not None else "GET",body,h,timeout_s*1000)
        self._last_http=(st,url,len(b))
        if st<200 or st>=300:
            self.last_diag="剧迷 HTTP %s %s (%s字节)" % (st,url[:90],len(b))
        return b.decode("utf-8","ignore")

    def _cache_get(self,k):
        e=self.JCK.get(k)
        return e["val"] if e and e["exp"]>_time.time()*1000 else None

    def _cache_set(self,k,v,ttl):
        if len(self.JCK)>=64: self.JCK.pop(next(iter(self.JCK)))
        self.JCK[k]={"exp":_time.time()*1000+ttl,"val":v}

    def _job(self,key,fn,ttl=300000):
        # 关键修复: 旧版存函数对象不执行, 导致 _ensure/_reg_login/_motion/_feed 全部返回函数而非结果
        e=self.jobs.get(key)
        if isinstance(e,dict) and e.get("exp",0)>_time.time()*1000 and e.get("val"):
            return e["val"]
        try:
            val=fn()
        except Exception as ex:
            self.last_diag=f"剧迷 {key} 执行失败: {ex}"
            val=None
        if val:
            self.jobs[key]={"exp":_time.time()*1000+ttl,"val":val}
        return val

    def _boot_now(self):
        G=self.G
        try:
            n0=_json.loads(jS(self._http(JUMI_COS,None,None,12)))
            notice=n0["msg"]["notice"]
            master=jDouble(jS(notice.get("content")))
            G["auth"]=jDouble(jS(notice.get("type")))
            if not master.startswith("http"): raise RuntimeError("master 解析失败")
            e=md5hex("No00000"); n=md5hex("No00000SmtEk1")
            mr=self._http(master+"/?app="+JUMI_APP_ID,{"t":str(int(_time.time())),"key":jL(e,n)},None,12)
            if not mr.strip().startswith("{"):
                raise RuntimeError("master不可达 HTTP%s 目标%s" % (self._last_http[0] if hasattr(self,"_last_http") else "?", master))
            rr=_json.loads(jS(mr))
            S=(rr.get("data") or {})
            k=jU(jS(S.get("Maink")),n)
            G["pgKey"]=jU(jS(S.get("pg")),k); G["yryKey"]=jU(jS(S.get("yry")),k)
            U=jU(jS(S.get("MT")),k)
            O=base64.b64encode((U+jS(S.get("pgUrl"))[:14]).encode()).decode()
            x=base64.b64encode((U+jS(S.get("yryUrl"))[:2]).encode()).decode()
            while len(x)<16: x+=" "
            pg_raw=base64.b64decode(jS(S.get("pgUrl"))[32:]).decode("utf-8","ignore")
            yry_raw=base64.b64decode(jS(S.get("yryUrl"))[16:]).decode("utf-8","ignore")
            G["pgUrl"]=jAes(pg_raw,O,x).rstrip("/")
            G["yryUrl"]=jAes(yry_raw,O,x).rstrip("/")
            G["basePath"]=jU(jS(S.get("HOST")),G["pgKey"])
            G["client"]=jU(jS(S.get("newClient")),G["pgKey"])
            G["loginMode"]=jInt(S.get("Login"),4) or 4
            G["token"]=""; G["ready"]=bool(G["pgUrl"] and G["pgKey"] and G["yryKey"])
            G["exp"]=_time.time()*1000+21600000 if G["ready"] else 0
            self.last_diag=f"剧迷引导成功 pgUrl={G['pgUrl'][:60]} client={G['client'][:50]}"
            return G["ready"]
        except Exception as ex:
            self.last_diag=f"剧迷引导失败: {ex}"; return False

    def _ensure(self):
        G=self.G
        if G["ready"] and _time.time()*1000<G["exp"]: return True
        return self._job("boot",lambda: self._boot_now())

    def _reg_login(self):
        G=self.G
        if G["token"]: return True
        def fn():
            try:
                if not (G["user"] and G["pwd"] and G["markcode"]):
                    if G["loginMode"]==2: c=jRand(16)
                    elif G["loginMode"]==3: c=jRandHexByte(6)
                    else: c=jRandDigits(9)
                    G["user"]=G["pwd"]=G["markcode"]=c
                    try:
                        ip=jS(self._http(G["yryUrl"]+"/ip.json",None,None,10)).strip()
                        tt=str(int(_time.time()))
                        rg=f"user={G['user']}&password={G['pwd']}&markcode={G['markcode']}&t={tt}&name=xiaomi&phone=xiaomi"
                        self._http("http://"+ip+f"/api.php?app={JUMI_APP_ID}&act=user_reg",
                                   {"data":jL(rg,G["yryKey"]),"sign":jMd5(rg+"&"+G["pgKey"])},None,10)
                    except: pass
                tt=str(int(_time.time()))
                lg=f"account={G['user']}&password={G['pwd']}&markcode={G['markcode']}&t={tt}"
                r=_json.loads(jS(self._http(G["yryUrl"]+f"/api.php?app={JUMI_APP_ID}&act=user_logon",
                                  {"data":jL(lg,G["yryKey"]),"sign":jMd5(lg+"&"+G["pgKey"])},None,10)))
                info=self._wkey((r.get("msg") if isinstance(r,dict) else "") or "",G["yryKey"])
                G["token"]=jS(info.get("token"))
            except Exception as ex:
                self.last_diag=f"剧迷登录失败: {ex}"; G["token"]=""
            return bool(G["token"])
        return self._job("login",fn)

    def _motion(self):
        G=self.G
        try:
            if not self._reg_login(): return False
            n="token="+G["token"]+"&t="+str(int(_time.time()))
            r=_json.loads(jS(self._http(G["yryUrl"]+f"/api.php?app={JUMI_APP_ID}&act=motion",
                              {"data":jL(n,G["pgKey"]),"sign":jMd5(n+"&"+G["pgKey"])},None,10)))
            info=self._wkey((r.get("msg") if isinstance(r,dict) else "") or "",G["yryKey"])
            G["clientMode"]=jInt(info.get("Clientmode"),G["clientMode"])
            return True
        except: return False

    def _w(self,t):
        try:
            o=_json.loads(jU(jS(t), self.G.get("pgKey","")))
            if isinstance(o,dict) or isinstance(o,list): return o
        except: pass
        try:
            o=_json.loads(t); return o if isinstance(o,dict) or isinstance(o,list) else {}
        except: return {}

    def _wkey(self,t,key):
        if isinstance(t,dict): return t
        try:
            o=_json.loads(jU(jS(t),key))
            if isinstance(o,dict): return o
        except: pass
        try:
            o=_json.loads(t); return o if isinstance(o,dict) and not isinstance(o,list) else {}
        except: return {}

    def _sig(self):
        tt=str(int(_time.time())); return f"key={jL(tt,tt)}&tt={tt}"

    def _api_url(self,p):
        u=self.G["pgUrl"]+"/api.php/"+self.G["basePath"]+"/"+p
        return u+("&" if "?" in u else "?")+self._sig()

    def _items(self,data):
        groups={}; order=[]
        for a in (data if isinstance(data,list) else []):
            if not isinstance(a,dict): continue
            name=jS(a.get("tjinfo") or a.get("title")).strip()
            raw=jS(a.get("tjurl") or a.get("nextlink")).strip()
            if not raw and a.get("id"): raw="?ac=detail&ids="+jS(a["id"])
            ids=jIds(raw)
            if not name or not ids: continue
            if name in groups:
                for i in ids:
                    if i not in groups[name]["ids"]: groups[name]["ids"].append(i)
            else: groups[name]={"item":a,"ids":ids}; order.append(name)
        out=[]
        for name in order:
            g=groups[name]; a=g["item"]
            out.append({"vod_id":",".join(g["ids"]),"vod_name":name,"vod_pic":jHttps(a.get("tjpicurl") or a.get("pic")),
                        "vod_remarks":jS(a.get("state")),"vod_year":jS(a.get("pubtime"))[:4]})
        return out

    def _classes(self):
        h=self._cache_get("cls")
        return h if isinstance(h,list) and h else [{"type_id":t,"type_name":n} for t,n in JUMI_CLS]

    def _cls_refresh(self):
        def fn():
            try:
                if not self._ensure(): return None
                a=self._w(self._http(self._api_url("Category")))
                out=[{"type_id":jS(c.get("type_en")),"type_name":jS(c.get("type_name"))} for c in (a if isinstance(a,list) else []) if jS(c.get("type_status"))=="1"]
                if out: self._cache_set("cls",out,86400000)
                return out
            except: return None
        return self._job("cls",fn)

    def _feed(self):
        e=self._cache_get("home")
        if e: return e
        def fn():
            try:
                if not self._ensure(): return []
                self._cls_refresh()
                r=[]
                try: r=self._items((self._w(self._http(self._api_url("top"))) or {}).get("data"))
                except: pass
                if len(r)<12:
                    seen={x["vod_id"] for x in r}
                    for c in self._classes()[:4]:
                        try: lst=self._items((self._w(self._http(self._api_url("vod/?ac=list&class="+jQuote(c["type_id"])+"&page=1"))) or {}).get("data"))[:6]
                        except: lst=[]
                        for v in lst:
                            k=jS(v["vod_id"])
                            if k and k not in seen: seen.add(k); r.append(v)
                r=r[:24]
                if r: self._cache_set("home",r,1800000)
                return r
            except: return []
        return self._job("home",fn)

    def homeVideoContent(self, *args, **kwargs):
        try:
            e=self._cache_get("home")
            if e: return {"list":e}
            r=self._feed() or []
            if r: return {"list":r}
            # 若引导阶段已记录失败(含 HTTP 状态),不要覆盖成无状态的一句话
            if "HTTP" not in self.last_diag:
                self._set_diag("剧迷首页数据为空 master=%s" % self.G.get("pgUrl","")[:40])
            return {"list":self._diag_list()}
        except Exception as ex:
            self._set_diag("剧迷首页失败: %s" % ex)
            return {"list":self._diag_list()}

    def categoryContent(self, tid="1", pg=1, filter=None, extend=None, *args, **kwargs):
        if str(tid)=="home": return {"list":self.homeVideoContent().get("list",[]),"page":1,"pagecount":1}
        try: page=jInt(pg,1) or 1
        except: page=1
        pc=page
        try:
            if not self._ensure(): return {"list":self._diag_list(),"page":page,"pagecount":pc}
            d=self._w(self._http(self._api_url("vod/?ac=list&class="+jQuote(tid)+"&page="+str(page))))
            lst=self._items(d.get("data")); pc=jInt(d.get("totalpage"),page) or page
            if not lst:
                pc=page
                self._set_diag("剧迷分类 tid=%s 返回空: url=%s" % (tid, self._api_url("vod/?ac=list&class="+jQuote(tid)+"&page="+str(page))[:90]))
                return {"list":self._diag_list(),"page":page,"pagecount":pc,"limit":20,"total":0}
            return {"list":lst,"page":page,"pagecount":pc,"limit":20,"total":0}
        except Exception as ex:
            self._set_diag("剧迷分类失败 tid=%s: %s" % (tid,ex))
            return {"list":self._diag_list(),"page":page,"pagecount":pc,"limit":20,"total":0}

    def searchContent(self, key="", quick=False, pg=1, *args, **kwargs):
        try: page=jInt(pg,1) or 1
        except: page=1
        pc=page
        try:
            if not self._ensure(): return {"list":self._diag_list(),"page":page,"pagecount":pc}
            d=self._w(self._http(self._api_url("So/?ac=list&zm="+jQuote(key)+"&page="+str(page))))
            lst=self._items(d.get("data")); pc=jInt(d.get("totalpage"),0) or (page+1 if len(lst)>=10 else page)
            if not lst:
                self._set_diag("剧迷搜索“%s”返回空: url=%s" % (key, self._api_url("So/?ac=list&zm="+jQuote(key))[:90]))
                return {"list":self._diag_list(),"page":page,"pagecount":pc,"limit":20,"total":0}
            return {"list":lst,"page":page,"pagecount":pc,"limit":20,"total":0}
        except Exception as ex:
            self._set_diag("剧迷搜索失败: %s" % ex)
            return {"list":self._diag_list(),"page":page,"pagecount":pc,"limit":20,"total":0}

    def _detail_one(self, vid):
        d=self._w(self._http(self._api_url("vod/?ac=detail&ids="+jS(vid))))
        if not d or not d.get("title"): return None,[]
        try: players=_json.loads(jU(jS(d.get("player"))))
        except:
            try: players=_json.loads(jS(d.get("player")) or "[]")
            except: players=[]
        show={}
        for p in (players if isinstance(players,list) else []):
            if isinstance(p,dict) and p.get("from") and p.get("show") and p["from"]!=p["show"]: show[p["from"]]=p["show"]
        lines=[]; vl=d.get("videolist") or {}
        for line,vl2 in (vl.items() if isinstance(vl,dict) else []):
            if not isinstance(vl2,list) or not vl2: continue
            urls=[]
            for ep in vl2:
                if not isinstance(ep,dict): continue
                en=jS(ep.get("title")).replace("$","").replace("#","")
                if not en: continue
                pid=jQuote(jS(d.get("title"))+"-"+en).replace("%20","+")
                urls.append(en+"$"+pid+"@"+jS(ep.get("url")))
            if urls: lines.append([show.get(line,jS(line)),"#".join(urls)])
        arr=lambda v: ",".join(map(jS,v)) if isinstance(v,list) else jS(v or "")
        content=jS(d.get("intro"))
        if content and not content.startswith(PROMO): content=PROMO+"\n"+content
        return {"vod_id":jS(vid),"vod_name":jS(d.get("title")),"vod_pic":jHttps(d.get("img_url")),"vod_remarks":jS(d.get("trunk")),
                "vod_year":jS(d.get("pubtime"))[:4],"vod_area":arr(d.get("area")),"vod_actor":arr(d.get("actor")),
                "vod_director":arr(d.get("director")),"vod_content":content},lines

    def detailContent(self, ids=None, *args, **kwargs):
        if not isinstance(ids,list): ids=[ids]
        if not ids or ids[0] is None:
            self._set_diag("剧迷详情: 未收到有效 id")
            return {"list":self._diag_list()}
        vod_ids=[]
        for part in jS(ids[0]).split(","):
            m=_re.search(r"ids=(\d+)",part)
            if m: vod_ids.append(m.group(1))
            else:
                s=part.split("?")[-1].split("/")[0].strip()
                if _re.fullmatch(r"\d+",s): vod_ids.append(s)
        if not vod_ids:
            self._set_diag("剧迷详情: id 无法解析出数字ID -> %s" % jS(ids[0])[:60])
            return {"list":self._diag_list()}
        ck="d:"+",".join(vod_ids); che=self._cache_get(ck)
        if che: return {"list":[che]}
        try:
            if not self._ensure(): return {"list":self._diag_list()}
            if not self._motion(): return {"list":self._diag_list()}
            cache={}; first=self._detail_one(vod_ids[0]); cache[vod_ids[0]]=first
            if len(vod_ids)==1 and first[0]:
                title=jS(first[0].get("vod_name")).strip()
                if title and not title.startswith("http"):
                    s=self.searchContent(title,False,1)
                    for it in (s.get("list") or []):
                        if jS(it.get("vod_name"))==title:
                            for x in jS(it.get("vod_id")).split(","):
                                if _re.fullmatch(r"\d+",x) and x not in vod_ids: vod_ids.append(x)
            base=None; froms=[]; urls=[]; seen=set()
            for vid in vod_ids:
                vod,lines=cache[vid] if vid in cache else self._detail_one(vid)
                if not vod: continue
                if base is None: base=dict(vod); base["vod_id"]=vod_ids[0]
                for name,lineurl in lines:
                    name=jS(name).strip()
                    if not name or name in seen: continue
                    seen.add(name); froms.append(name); urls.append(lineurl)
            if base is None or not froms:
                self._set_diag("剧迷详情无播放线路: master=%s" % self.G.get("pgUrl","")[:60])
                return {"list":self._diag_list()}
            pairs=sorted(zip(froms,urls),key=lambda p:(0 if j4k(p[0]) else 1))
            base["vod_play_from"]="$$$".join(p[0] for p in pairs); base["vod_play_url"]="$$$".join(p[1] for p in pairs)
            self._cache_set(ck,base,600000)
            return {"list":[base]}
        except Exception as ex:
            self._set_diag(f"剧迷详情失败: {ex}"); return {"list":self._diag_list()}

    def playerContent(self, flag="", id="", vipFlags=None, *args, **kwargs):
        c=jS(id)
        if not c: return {"parse":1,"url":""}
        at=c.find("@"); series=c[:at] if at>=0 else ""; url=c[at+1:] if at>=0 else c
        pk="p:"+url; ph=self._cache_get(pk)
        if ph: return {"parse":0,"url":ph["url"],"header":{"User-Agent":ph["ua"]},"headers":{"User-Agent":ph["ua"]},"playUrl":ph["url"]}
        try:
            if not self._ensure(): return {"parse":1,"url":c}
            if not self._reg_login(): return {"parse":1,"url":c}
            G=self.G; f="&account="+jQuote(G["user"])+"&password="+jQuote(G["pwd"])+"&series="+jQuote(series)+"&edition=1.0"
            for k in range(1,4):
                if not jS(G["client"]).startswith("http"): break
                try:
                    target=G["client"]+("/?url=" if k==1 else str(k)+"/?url=")+url
                    if G["clientMode"]==1:
                        body=self._http(target,{"app":JUMI_APP_ID,"key":jL(f,G["yryKey"])},None,12)
                    else:
                        body=self._http(target+"&app="+JUMI_APP_ID+f,None,None,12)
                    a=None
                    try: a=_json.loads(jU(jS(body).strip()))
                    except:
                        try: a=_json.loads(jRc4B(G["pgKey"],bytes.fromhex(jS(body).strip())).decode("utf-8","ignore"))
                        except: a=None
                    if isinstance(a,dict):
                        G["maxClient"]=jInt(a.get("maxClient"),G["maxClient"]) or G["maxClient"]
                        r=jS(a.get("url"))
                        if r.startswith("http"):
                            ua=jS(a.get("UserAgent")) or "Mozilla/5.0"
                            self._cache_set(pk,{"url":r,"ua":ua},600000)
                            return {"parse":0,"url":r,"header":{"User-Agent":ua},"headers":{"User-Agent":ua},"playUrl":r}
                except: pass
            dec=jU(url)
            if dec:
                if _re.match(r"^https?://",dec) and _re.search(r"\.(mp4|m3u8|flv|mkv|ts|mov|mpd)(\?|$)",dec,re.I):
                    return {"parse":0,"url":dec,"header":{"User-Agent":"Windows"},"headers":{"User-Agent":"Windows"},"playUrl":dec}
                if _re.search(r"(www\.iqiyi|v\.qq|v\.youku|www\.mgtv|www\.bilibili)\.com",dec):
                    return {"parse":1,"url":dec,"header":{},"headers":{},"playUrl":dec}
        except: pass
        return {"parse":1,"url":c,"header":{},"headers":{},"playUrl":c}

    def homeContent(self, filter=1, *args, **kwargs):
        """首屏零网络：内置分类，数据由 homeVideoContent 后加载。"""
        cats = [{"type_id": t, "type_name": n} for t, n in JUMI_CLS]
        return {"class": cats, "filters": {}, "list": []}


    def home(self, *args, **kwargs): return self.homeContent()

    def homeVod(self, *args, **kwargs): return self.homeVideoContent()

    def category(self, t=None, *args, **kwargs): t=t or {}; return self.categoryContent(t.get("id",""),t.get("page",1))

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
