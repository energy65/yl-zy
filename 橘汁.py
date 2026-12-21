# -*- coding: utf-8 -*-
"""
☀TVBox/FongMi type=3 Python 源插件 · 标准库重写版
协议：protobuf 请求体 + AES-256-ECB 参数加密 + RSA(PKCS#1 v1.5) 签名。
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


# ============ 橘汁线路业务 ============
import json as _json, re as _re, random as _random, string as _string, base64 as _b64, urllib.parse as _uq
JZ_HOSTS = ["https://juziappcc.hzhcbkj.cn", "http://juziappcc.hzhcbkj.cn", "http://juziapp.hzhcbkj.cn", "https://juzhi777.app"]
JZ_SAFE_CODE = b"ZU1DSFFWNENKMDYXVUQRN0ZJDUC4PQ=="
JZ_SAFE_SECRET = b"OC1A06E197EF10CF3F6058CA7A803B5E"
JZ_RSA_N = int("a9f44938c0895002dc059ee05196c162a30dadafee1439c88678d29b63b9cbef"
    "87ad52a51be9fbe939238784511f69695fc14a4e075ef1dc910bdcda35f677e3"
    "09e558ad83e3949720a2a5161ffb5f21f140416bedc4120194a6b3921c3c7770"
    "a1cac5a679646290aaa406c551638a2a34fba3e2c8e6e99ba5b74538238a6b45", 16)
JZ_VAPP = "3070"
JZ_ALNUM = _string.ascii_letters + _string.digits
JZ_CATS = [["home","推荐"],["21","电视剧"],["20","电影"],["22","综艺"],["23","动漫"],["24","短剧"],["25","直播"],["26","漫剧"]]
JZ_HEADERS = {"Content-Type":"application/x-protobuf","Accept":"application/x-protobuf","User-Agent":"okhttp/3.12.1"}
PROMO = "更多影视资源请关注微信公众号：源力软件汇"

def jz_aes_b64(key, plain):
    if isinstance(plain, str): plain = plain.encode("utf-8")
    return b64e(aes_ecb_encrypt(key, _pkcs7_pad(plain)))
def jz_rsa_b64(data): return b64e(rsa_pkcs1_encrypt(JZ_RSA_N, 65537, data))
def jz_fstr(no, value): return pb_field(no, 2, value if isinstance(value, bytes) else str(value).encode("utf-8"))
def jz_fint(no, value): return pb_field(no, 0, int(value))
def jz_pb(data): return pb_map(data)
def jz_first(f, no):
    a = f.get(no); return a[0] if a else None
def jz_text(v):
    if v is None: return ""
    if isinstance(v, bytes): return v.decode("utf-8","ignore")
    return str(v)
def jz_str(f, no): return jz_text(jz_first(f, no))
def jz_int(f, no, default=0):
    v = jz_first(f, no); return default if v is None else int(v)
def jz_cover(seg):
    if not seg: return ""
    f = jz_pb(seg); return jz_str(f,2) or jz_str(f,1)
def jz_strip(t):
    s = str(t or "")
    s = _re.sub(r"<br\s*/?>", "\n", s, flags=_re.I); s = _re.sub(r"<[^>]*>", "", s)
    for a,b in [("&lt;","<"),("&gt;",">"),("&quot;",'"'),("&nbsp;"," "),("&amp;","&")]: s = s.replace(a,b)
    return s.strip()
def jz_page(v):
    try:
        n = int(v); return n if n>0 else 1
    except: return 1
def jz_token(n): return "".join(_random.choice(JZ_ALNUM) for _ in range(n-1)) + "="
def jz_b64e(obj): return "zj:" + base64_urlsafe_encode(_json.dumps(obj, ensure_ascii=False).encode("utf-8"))
def jz_b64d(text):
    raw = str(text or "")
    if raw.startswith("zj:"): raw = raw[3:]
    return _json.loads(b64u_d(raw).decode("utf-8"))
def jz_quote_plus(s): return _uq.quote(str(s), safe="").replace("%20","+")
def base64_urlsafe_encode(b): return base64.urlsafe_b64encode(b).decode().rstrip("=")

def jz_public_params(ts, r16):
    p = {"country":"CN","vName":"3.0.7.0","cpuId":"Qualcomm%20Technologies%2C%20Inc%20MSM8998","young":0,
         "facturer":"samsung","pkg":"com.asjdhjhd.mgd.p3","uuid":"3342CF6E5B34747029419DBA6B159A35",
         "resolution":"720x1280","mac":"00%3Adb%3A1e%3A1b%3Aa8%3Ae8","abid":"4365","model":"SM-N9700",
         "plat":"android","udid":"3342CF6E5B34747029419DBA6B159A35","dpi":"320","net":"1","lang":"zh",
         "brand":"samsung","density":"2.0","appName":"%E6%A9%98%E6%B1%81","cpu":"x86_64","chid":"10000",
         "carrier":"%E7%A7%BB%E5%8A%A8","v":"1","tenantId":"","_vOsCode":"28","vOs":"9","vApp":JZ_VAPP,
         "device":"0","androidID":"f00b0e69983f85a9","timestamp":ts,"random_str":r16}
    p["sig"] = jz_rsa_b64(str(ts)+r16+JZ_VAPP)
    sa = jz_aes_b64(JZ_SAFE_SECRET, str(ts)+r16)
    p["sig2"] = sa[:8]; p["sig3"] = sa[8:]
    return _json.dumps(p, ensure_ascii=False)

def jz_build_body(params, ts):
    kv = "&".join(f"{k}={params[k]}" for k in params)
    r8 = jz_token(8); fake = jz_token(20)
    encrypted = jz_aes_b64(JZ_SAFE_CODE, kv+str(ts))
    merged = r8 + encrypted
    return jz_fstr(1, merged[:20]) + jz_fstr(2, merged[20:]) + jz_fstr(3, fake) + jz_fint(4, ts) + jz_fstr(5, r8)

class Spider:
    """橘汁 TVBox/FongMi type=3 源。
FongMi 经 Chaquopy(CPython) 注入 self.net(req)；本类不覆盖它。
纯标准库、单文件自包含；入口返回 Python 原生 dict/list，不做 json.dumps。
"""

    def __init__(self, *args, **kwargs):
        # 关键：绝不覆盖宿主注入的 self.net / self.fetch
        if not hasattr(self, "net"):
            self.net = None

        self.host = JZ_HOSTS[0]
        self.CACHE = {}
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
        return "橘汁"


    def init(self, extend="", *args, **kwargs):
        return {}

    def _set_diag(self, msg, *args, **kwargs):
        """记录诊断，并生成一条真机列表里可见的诊断卡片。"""
        self.last_diag = str(msg or "")
        self._diag_vod = {
            "vod_id": "__diag__",
            "vod_name": "诊断[橘汁] " + self.last_diag[:120],
            "vod_pic": "",
            "vod_remarks": "请在源设置里检查网络/域名 extend",
        }
        return self._diag_vod

    def _diag_list(self, *args, **kwargs):
        v = getattr(self, "_diag_vod", None)
        if v is None and getattr(self, "last_diag", ""):
            v = self._set_diag(self.last_diag)
        return [v] if v else []


    def _api(self, path, params, kind="list", deadline=None):
        ts = int(time.time()*1000); body = jz_build_body(params, ts)
        hosts = [self.host] + [h for h in JZ_HOSTS if h != self.host]
        payload = b""
        for base in hosts:
            timeout = 12000
            if deadline is not None:
                rem = deadline - int(time.time()*1000)
                if rem <= 200: break
                timeout = max(1500, min(12000, rem))
            r16 = jz_token(16)
            query = "&".join(_uq.quote(k)+"="+jz_quote_plus(str(params[k])) for k in params)
            url = base+path+"?"+query
            headers = dict(JZ_HEADERS); headers["publicParams"] = jz_public_params(ts, r16)
            st, b, hd = _req(self, url, "POST", body, headers, timeout)
            self.last_diag = f"橘汁 {base}{path} HTTP {st} 返回 {len(b)} 字节"
            if st == 200 and b:
                self.host = base; payload = b; break
        if not payload: return {"error": "接口无返回（"+(self.last_diag or "网络失败")+"）"}
        txt = payload.decode("utf-8","ignore").lstrip()
        if txt.startswith("{"):
            try:
                d = _json.loads(txt); return {"error": str(d.get("message") or d.get("msg") or "接口报错")}
            except: return {"error": "接口返回数据无法解析"}
        f = jz_pb(payload); code = jz_int(f,1,-1)
        if code != 200: return {"error": jz_str(f,2) or f"请求失败({code})"}
        data = jz_first(f,3) or b""
        if not data: return {"error": "接口没有返回数据"}
        fields = jz_pb(data)
        if kind == "list": return {"items": [jz_pb(seg) for seg in (fields.get(1) or [])]}
        return {"fields": fields}

    def _videos(self, raw):
        out = []
        for f in raw:
            vid = jz_int(f,3); name = jz_str(f,5)
            if not vid or not name: continue
            out.append({"vod_id":str(vid),"vod_name":name,"vod_pic":jz_cover(jz_first(f,2)),
                        "vod_remarks":jz_str(f,13),"vod_year":jz_str(f,14),"vod_area":jz_str(f,1),
                        "vod_actor":jz_str(f,12),"vod_director":jz_str(f,7),"vod_content":jz_strip(jz_str(f,4))})
        return out

    def homeVideoContent(self, *args, **kwargs):
        r = self._api("/api/proto/v5/drama/search", {"page":"1","pagesize":"20"}, "list")
        return {"list": [] if r.get("error") else self._videos(r.get("items") or [])}

    def categoryContent(self, tid="1", pg=1, filter=None, extend=None, *args, **kwargs):
        tid = jz_text(tid if tid not in (None,"") else "home").strip(); page = jz_page(pg)
        if not tid or tid=="home":
            items = self.homeVideoContent().get("list",[])
            return {"list":items,"page":page,"pagecount":1,"limit":len(items),"total":len(items)}
        r = self._api("/api/proto/v5/drama/category", {"typeId1":tid,"page":str(page),"pagesize":"20"}, "list")
        if r.get("error"): return {"list":[],"page":page,"pagecount":page,"limit":0,"total":0}
        lst = self._videos(r.get("items") or []); more = len(lst)>=20
        return {"list":lst,"page":page,"pagecount":page+1 if more else page,"limit":len(lst),"total":page*20 if more else (page-1)*20+len(lst)}

    def searchContent(self, key="", quick=False, pg=1, *args, **kwargs):
        page = jz_page(pg); key = str(key or "").strip()
        if not key: return {"list":[],"page":page,"pagecount":1,"limit":20,"total":0}
        r = self._api("/api/proto/v5/drama/search", {"page":str(page),"pagesize":"20","searchKeys":key}, "list")
        if r.get("error"): return {"list":[],"page":page,"pagecount":1,"limit":20,"total":0}
        lst = self._videos(r.get("items") or []); more = len(lst)>=20
        return {"list":lst,"page":page,"pagecount":page+1 if more else page,"limit":len(lst),"total":page*20 if more else (page-1)*20+len(lst)}

    def detailContent(self, ids=None, *args, **kwargs):
        if not isinstance(ids, list): ids = [ids]
        vid = jz_text(ids[0] if ids else "").strip()
        if not vid: return {"list":[]}
        r = self._api("/api/proto/v5/drama/getDetail", {"id":vid}, "detail")
        if r.get("error") or not r.get("fields"): return {"list":[]}
        fields = r["fields"]; videos = fields.get(29) or []
        if not videos: return {"list":[]}
        groups = {}; order = []
        for seg in videos:
            vf = jz_pb(seg); source = jz_str(vf,9) or jz_str(vf,11) or "default"; path = jz_str(vf,4)
            if not path: continue
            if source not in groups: groups[source] = {"name":jz_str(vf,10) or source,"eps":[]}; order.append(source)
            ep = jz_int(vf,13); name = jz_str(vf,2)
            if not name or _re.fullmatch(r"\d+", name): name = f"第{ep}集" if ep>0 else "正片"
            groups[source]["eps"].append({"name":name,"s":source,"p":path})
        idx = {s:i for i,s in enumerate(order)}
        order.sort(key=lambda a:(0 if _re.search(r"4k",groups[a]["name"] or a,_re.I) else 1, idx[a]))
        play_from = []; play_url = []
        for source in order:
            g = groups[source]
            if not g["eps"]: continue
            label = g["name"] or source
            if label in play_from: label = label+"-"+str(len(play_from))
            play_from.append(label)
            play_url.append("#".join(e["name"]+"$"+jz_b64e({"s":e["s"],"p":e["p"]}) for e in g["eps"]))
        if not play_from: return {"list":[]}
        content = jz_strip(jz_str(fields,6))
        if content and not content.startswith(PROMO): content = PROMO+"\n"+content
        return {"list":[{"vod_id":vid,"vod_name":jz_str(fields,9),"vod_pic":jz_cover(jz_first(fields,2)),
            "vod_remarks":jz_str(fields,26),"vod_year":jz_str(fields,18),"vod_area":jz_str(fields,1),
            "vod_actor":jz_str(fields,25),"vod_director":jz_str(fields,12),"vod_content":content,
            "vod_play_from":"$$$".join(play_from),"vod_play_url":"$$$".join(play_url)}]}

    def playerContent(self, flag="", id="", vipFlags=None, *args, **kwargs):
        header = {"User-Agent":"okhttp/3.12.1"}
        raw = str(id or "").strip(); di = raw.find("$")
        if di>=0: raw = raw[di+1:].strip()
        try: payload = jz_b64d(raw)
        except:
            self._set_diag("橘汁播放id解码失败 %s" % raw[:30])
            return {"parse":0,"url":"","header":header,"diagnosis":"诊断[橘汁] "+self.last_diag[:120]}
        source = jz_text(payload.get("s")); path = jz_text(payload.get("p"))
        if not source or not path: return {"parse":0,"url":"","header":header}
        r = self._api("/api/proto/v5/videoUsableUrl", {"vodPlayFrom":source,"playUrl":jz_quote_plus(path)}, "url", int(time.time()*1000)+12000)
        if r.get("error"):
            self._set_diag("橘汁播放接口失败 %s" % r.get("error"))
            return {"parse":0,"url":"","header":header,"diagnosis":"诊断[橘汁] "+self.last_diag[:120]}
        url = jz_str(r.get("fields") or {}, 1)
        if not _re.match(r"^https?://", url):
            self._set_diag("橘汁播放地址为空 source=%s" % source)
            return {"parse":0,"url":"","header":header,"diagnosis":"诊断[橘汁] "+self.last_diag[:120]}
        return {"parse":0,"url":url,"header":header,"headers":header,"playUrl":url}

    def homeContent(self, filter=1, *args, **kwargs):
        """首屏零网络：只返回内置分类与筛选，数据由 homeVideoContent 后加载。"""
        cats = [{"type_id": str(c[0]), "type_name": c[1]} for c in JZ_CATS]
        flt = {}
        for c in JZ_CATS:
            flt[str(c[0])] = []
        return {"class": cats, "filters": flt, "list": []}


    def home(self, *args, **kwargs): return self.homeContent()

    def homeVod(self, *args, **kwargs): return self.homeVideoContent()

    def category(self, t=None, *args, **kwargs): t=t or {}; return self.categoryContent(t.get("id","home"),t.get("page",1),t.get("filters"),t.get("extend"))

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
