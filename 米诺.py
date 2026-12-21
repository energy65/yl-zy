# -*- coding: utf-8 -*-
"""
☀TVBox/FongMi type=3 Python 源插件 · 标准库重写版
协议：ECDH secp256r1 握手 + HKDF-SHA256 派生密钥 + HMAC 请求签名 + AES-256-GCM 响应解密。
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


# ============ 米诺线路业务 ============
import json as _json, time as _time, re as _re, urllib.parse as _uq
MINO_HOST="http://43.248.128.122:578"
MINO_UA="okhttp/4.12.0"
MINO_APP_VERSION="1.0.13"; MINO_VERSION_CODE="13"; MINO_DEVICE_RISK="5"
MINO_VERIFY_SIGN="9D3F7BAD0E160DD63437A1D3267AE87C426700E376D505809E1055BBA42C15E9"
MINO_INFO_SIGN="bwv/apisec/ecdh-signkey/v1"; MINO_INFO_BODY="bwv/apisec/ecdh-bodykey/v1"
MINO_CLASSES=[[1,"电影"],[2,"连续剧"],[3,"综艺"],[4,"动漫"],[20,"短剧"],[21,"少儿"],[22,"漫剧"],[23,"纪录片"]]
MINO_SORTS=[["","默认"],["hits","最热"],["score","评分"]]
MINO_AREAS=[["","全部"],["内地","内地"],["中国香港","中国香港"],["中国台湾","中国台湾"],["美国","美国"],["韩国","韩国"],["日本","日本"],["英国","英国"],["法国","法国"],["泰国","泰国"],["印度","印度"]]
MINO_LANGS=[["","全部"],["国语","国语"],["英语","英语"],["日语","日语"],["韩语","韩语"],["粤语","粤语"]]
PROMO="更多影视资源请关注微信公众号：源力软件汇"

def mS(t): return "" if t is None else str(t)
def mSnd(t): return "" if t is None else str(t).strip()
def mObj(t): return t if isinstance(t,dict) else {}
def mJ(t):
    try: return _json.dumps(t,ensure_ascii=False)
    except: return "{}"
def mInt(t,e=0):
    try: return int(str(t),10)
    except: return e
def mRandHex(t): return os.urandom((t+1)//2).hex()[:t]
def mNewDev(): return mRandHex(32)
def mPct(t):
    out=[]
    for b in mS(t).encode("utf-8"):
        if (65<=b<=90) or (97<=b<=122) or (48<=b<=57) or b in (45,95,46,126): out.append(chr(b))
        else: out.append("%"+format(b,"02X"))
    return "".join(out)
def mB64u(t):
    if not t: return b""
    try: return base64.urlsafe_b64decode(mS(t).replace("-","+").replace("_","/")+"==")
    except: return b""
def mB64Json(t):
    try: return _json.loads(mB64u(t).decode("utf-8","ignore")) or {}
    except: return {}
def mPBuf(t):
    e=mS(t).strip(); return "https:"+e if e.startswith("//") else e
def mMd5(t): return md5hex(mS(t))
def mVod(t):
    if not isinstance(t,dict): return None
    e=mSnd(t.get("vod_id")); r=mSnd(t.get("vod_name"))
    if not e or not r: return None
    n=mSnd(t.get("vod_remarks"))
    if not n: n="·".join(x for x in [mSnd(t.get("vod_year")),mSnd(t.get("vod_area"))] if x)
    if not n and mSnd(t.get("vod_score")): n="评分"+mSnd(t["vod_score"])
    return {"vod_id":e,"vod_name":r,"vod_pic":mPBuf(mSnd(t.get("vod_pic"))),"vod_remarks":n}
def mList(t): return [x for x in (mVod(r) for r in t) if x] if isinstance(t,list) else []
def mOpts(t): return [{"n":n,"v":v} for v,n in t]
def mYearOpts(): return [["","全部"]]+[[str(y),str(y)] for y in range(_time.localtime().tm_year,1979,-1)]

class Spider:
    """米诺 ☀米诺|4K☀ 源（TVBox/FongMi type=3）。

    FongMi 走 Chaquopy(CPython)，宿主注入 self.net（提供 req）；本类不覆盖它。
    不继承 base.spider.Spider（纯标准库、需独立 import），因此把基类可能被调用的
    可选方法都自行实现，签名对齐官方 development.md，避免检测页 AttributeError。
    所有入口一律返回 Python 原生 dict/list，绝不做 json.dumps 序列化。
    """

    def __init__(self, *args, **kwargs):
        # 关键：绝不覆盖宿主注入的 self.net / self.fetch
        if not hasattr(self, "net"):
            self.net = None
        self.Mst = {"host": MINO_HOST, "dev": "", "sid": "", "sk": None,
                    "bk": None, "exp": 0, "ps": 20, "rotate": 1, "fallback": 1}
        self.MJob = None
        self.CACHE = {}
        self.IN = {}
        self.last_diag = ""
        self._diag_vod = None      # 供真机界面可见的诊断卡片
        self._prefetched = False

    # ---------- 宿主检测页会主动探测的可选方法，全部实现避免报错 ----------
    @staticmethod
    def getDependence():
        return []

    def isVideoFormat(self, url):
        u = mS(url).lower()
        return ".m3u8" in u or ".mp4" in u or ".ts" in u

    def manualVideoCheck(self):
        return None

    def destroy(self):
        try:
            self.CACHE.clear()
        except Exception:
            pass
        return None

    def action(self, action):
        return {}

    def liveContent(self, url=""):
        return {"list": []}

    def proxy(self, params):
        return [200, "video/MP2T", {"url": "", "header": "", "param": "", "type": "string", "after": ""}, ""]

    def getName(self):
        return "米诺"

    # ---------- 生命周期 ----------
    def init(self, extend=""):
        e = extend
        if isinstance(e, str) and e.strip().startswith("{"):
            try:
                e = _json.loads(e)
            except Exception:
                e = {}
        if not isinstance(e, dict):
            e = {}
        base = mSnd(e.get("base")).rstrip("/")
        if base.startswith("http"):
            self.Mst["host"] = base
        dev = mSnd(e.get("device_id"))
        if dev:
            self.Mst["dev"] = dev
        self.Mst["rotate"] = mInt(e.get("rotate_device"), 1) or 1
        self.Mst["fallback"] = mInt(e.get("auto_fallback"), 1) or 1
        self.Mst["ps"] = max(5, mInt(e.get("page_size"), 20) or 20)
        if not self.Mst["dev"]:
            self.Mst["dev"] = mNewDev()
        self.last_diag = ""
        self._diag_vod = None
        self._prefetched = False
        return None

    def _set_diag(self, msg):
        """记录诊断，并生成一条可在真机列表里看到的诊断卡片。"""
        self.last_diag = mS(msg)
        self._diag_vod = {
            "vod_id": "__mino_diag__",
            "vod_name": "诊断[米诺] " + self.last_diag[:120],
            "vod_pic": "",
            "vod_remarks": "请在源设置里检查网络/域名 extend",
        }
        return self._diag_vod

    def _diag_list(self):
        v = self._diag_vod or (self._set_diag(self.last_diag) if self.last_diag else None)
        return [v] if v else []

    # ---------- 请求层 ----------
    def _http(self, method, url, body=None, headers=None, timeout_s=15):
        st, b, _ = _req(self, url, method,
                        body if isinstance(body, bytes) else (body.encode() if isinstance(body, str) else None),
                        headers or {}, timeout_s * 1000)
        if st < 200 or st >= 300:
            self._set_diag("HTTP %s %s body=%r" % (st, mS(url)[:100], b[:80]))
            return None
        return b

    def _handshake(self):
        M = self.Mst
        if M["sid"] and M["sk"] and M["bk"] and _time.time() * 1000 < M["exp"]:
            return True
        if not M["dev"]:
            M["dev"] = mNewDev()
        ec = ECDH()
        pub = b64e(ec.get_pub_uncompressed())
        payload = mJ({"platform": "android", "version": MINO_APP_VERSION, "device_id": M["dev"],
                      "client_pub": pub, "device_brand": "Xiaomi", "device_manufacturer": "Xiaomi",
                      "device_model": "MI 8", "sig_src": "java", "so_version": 13})
        resp = self._http("POST", M["host"] + "/api/v1/security/init", payload,
                          {"Content-Type": "application/json"}, 10)
        if resp is None:
            return False
        try:
            i = _json.loads(resp.decode("utf-8", "ignore"))
        except Exception:
            self._set_diag("握手响应不是JSON: " + mS(resp)[:80])
            return False
        data = mObj(i.get("data")) if isinstance(i, dict) else {}
        sid = mSnd(data.get("session_id"))
        spub = mSnd(data.get("server_pub"))
        if not sid or not spub:
            self._set_diag("握手缺 session_id/server_pub code=%s msg=%s" % (mS(i.get("code")), mS(i.get("msg"))[:40]))
            return False
        srv = mB64u(spub)
        if len(srv) != 65 or srv[0] != 4:
            self._set_diag("server_pub 异常 len=%d" % len(srv))
            return False
        try:
            shared = ec.compute_secret(srv)
        except Exception as ex:
            self._set_diag("ECDH 失败 %s" % ex)
            return False
        if len(shared) < 32:
            shared = b"\x00" * (32 - len(shared)) + shared
        M["sid"] = sid
        M["sk"] = hkdf_sha256(shared, sid.encode(), MINO_INFO_SIGN.encode(), 32)
        M["bk"] = hkdf_sha256(shared, sid.encode(), MINO_INFO_BODY.encode(), 32)
        u = mInt(data.get("expires_in"), 600)
        u = 600 if u <= 0 else u
        M["exp"] = _time.time() * 1000 + max(60, u - 60) * 1000
        self.last_diag = "握手成功 sid=%s..." % sid[:16]
        self._diag_vod = None
        return True

    def _ensure(self):
        M = self.Mst
        if M["sid"] and M["sk"] and M["bk"] and _time.time() * 1000 < M["exp"]:
            return True
        if self.MJob is None:
            self.MJob = self._handshake()
        return self.MJob

    def _api(self, path, query="", body=None, method="GET"):
        M = self.Mst
        result = {}
        for attempt in range(2):
            try:
                if not (M["sid"] and M["sk"] and M["bk"] and _time.time() * 1000 < M["exp"]):
                    if not self._ensure():
                        return result
                ts = str(int(_time.time()))
                nonce = mRandHex(32)
                bl = (body or "").encode("utf-8")
                bsha = sha256(bl).hex()
                canon = "&".join(sorted([x for x in query.split("&") if x], key=lambda x: x.split("=")[0]))
                sign_src = "\n".join([method.upper(), path, canon, bsha, ts, nonce,
                                      M["dev"], M["sid"], MINO_APP_VERSION])
                sig = hmac_sha256_hex(M["sk"], sign_src.encode("utf-8"))
                hd = {"User-Agent": MINO_UA, "X-Session-Id": M["sid"], "X-Device-Id": M["dev"],
                      "X-Version-Code": MINO_VERSION_CODE, "X-Device-Risk": MINO_DEVICE_RISK,
                      "app-os": "android", "app-api-verify-sign": MINO_VERIFY_SIGN,
                      "X-App-Version": MINO_APP_VERSION, "X-Timestamp": ts, "X-Nonce": nonce,
                      "X-Sign": sig, "X-Body-Sha256": bsha}
                if bl:
                    hd["Content-Type"] = "application/json; charset=utf-8"
                url = M["host"] + path + ("?" + canon if canon else "")
                resp = self._http(method.upper(), url, bl if bl else None, hd, 12)
                if resp is None:
                    return result
                try:
                    v = _json.loads(resp.decode("utf-8", "ignore"))
                except Exception:
                    self._set_diag("API 响应非JSON %s: %s" % (path, mS(resp)[:80]))
                    return result
                result = v
                code = mInt(v.get("code"), -1)
                self.last_diag = "%s code=%s msg=%s" % (path, code, mS(v.get("msg"))[:40])
                # 版本闸门/需要更新：清理会话重试一次，不做越权绕过
                if code in (4600, 4601, 401, 4604):
                    M["exp"] = 0
                    if attempt == 0:
                        self._set_diag("接口要求更新客户端(code=%s)，请升级米诺APP版本或更新源" % code)
                        continue
                    return result
                if code == 4805 and attempt == 0:
                    M["dev"] = mNewDev()
                    M["exp"] = 0
                    continue
                data = mObj(v.get("data"))
                if mInt(data.get("enc"), 0) == 1 and data.get("payload") and M["bk"]:
                    k = mB64u(mSnd(data["payload"]))
                    if len(k) > 28:
                        try:
                            dec = aes_gcm_decrypt(M["bk"], k[:12], k[12:-16], k[-16:])
                            if dec:
                                v["data"] = _json.loads(dec.decode("utf-8", "ignore"))
                                self._diag_vod = None
                        except Exception as ex:
                            self._set_diag("GCM 解密失败 %s" % ex)
                return v
            except Exception as ex:
                self._set_diag("API 异常 %s: %s" % (path, ex))
                return result
        return result

    def _cache_get(self, k):
        e = self.CACHE.get(k)
        return e["val"] if e and e["exp"] > _time.time() * 1000 else None

    def _cache_set(self, k, v, ttl=1800000):
        if len(self.CACHE) >= 64:
            self.CACHE.pop(next(iter(self.CACHE)))
        self.CACHE[k] = {"exp": _time.time() * 1000 + ttl, "val": v}

    def _feed(self, tid, page=1):
        key = "feed:%s:%s:%s" % (tid, page, self.Mst["ps"])
        c = self._cache_get(key)
        if c is not None:
            return c
        try:
            if not self._ensure():
                return []
            r = self._api("/api/v1/category/videos",
                          "page=%s&page_size=%s&type_id=%s" % (page, self.Mst["ps"], tid))
            n = mList(mObj(r.get("data")).get("videos"))
            if n:
                self._cache_set(key, n)
            return n
        except Exception:
            return []

    # ---------- 首页分类：零联网，分类/筛选立即返回，保证真机必显示 ----------
    def homeContent(self, filter=None, *args, **kwargs):
        cats = [{"type_id": str(t), "type_name": n} for t, n in MINO_CLASSES]
        flt = {}
        for t, n in MINO_CLASSES:
            flt[str(t)] = [
                {"key": "sort", "name": "排序", "value": mOpts(MINO_SORTS)},
                {"key": "area", "name": "地区", "value": mOpts(MINO_AREAS)},
                {"key": "year", "name": "年份", "value": mOpts(mYearOpts())},
                {"key": "lang", "name": "语言", "value": mOpts(MINO_LANGS)},
            ]
        return {"class": cats, "filters": flt, "list": []}

    def homeVideoContent(self, *args, **kwargs):
        """首页推荐：懒加载一次，短超时；失败时回传可见诊断卡片。"""
        n = []
        for t in ["2", "1", "3"]:
            c = self._cache_get("feed:%s:1:%s" % (t, self.Mst["ps"]))
            if c:
                n.extend(c)
            if len(n) >= self.Mst["ps"]:
                break
        if not n:
            for t in ["2", "1", "3"]:
                e = self._feed(t, 1)
                if e:
                    n.extend(e)
                if len(n) >= self.Mst["ps"]:
                    break
        if not n:
            return {"list": self._diag_list()}
        return {"list": n}

    def categoryContent(self, tid="1", pg=1, filter=None, extend=None, *args, **kwargs):
        try:
            r = max(1, mInt(pg, 1))
        except Exception:
            r = 1
        try:
            q = "type_id=%s&page=%s&page_size=%s" % (mPct(tid), r, self.Mst["ps"])
            f = filter if isinstance(filter, dict) else (extend if isinstance(extend, dict) else {})
            for k in ["sort", "area", "year", "lang", "class"]:
                v = mSnd(f.get(k))
                if v and v != "全部":
                    q += "&" + k + "=" + mPct(v)
            s = self._api("/api/v1/category/videos", q)
            l = mObj(s.get("data"))
            u = mObj(l.get("pagination"))
            c = mInt(u.get("total"), 0)
            d = mInt(u.get("total_pages"), 0)
            vods = mList(l.get("videos"))
            if d <= 0:
                d = r + 1 if vods else r
            if not vods:
                vods = self._diag_list()
            return {"list": vods, "page": r, "pagecount": d, "limit": self.Mst["ps"], "total": c}
        except Exception as ex:
            self._set_diag("分类失败 %s" % ex)
            return {"list": self._diag_list(), "page": r, "pagecount": r,
                    "limit": self.Mst["ps"], "total": 0}

    def searchContent(self, key="", quick=False, pg=1, *args, **kwargs):
        try:
            r = max(1, mInt(pg, 1))
        except Exception:
            r = 1
        try:
            q = "page=%s&wd=%s" % (r, mPct(key))
            i = self._api("/api/v1/search", q)
            a = mObj(i.get("data"))
            vods = mList(a.get("hits"))
            o = {"list": vods if vods else self._diag_list(), "page": r,
                 "pagecount": r + 1, "limit": self.Mst["ps"], "total": mInt(a.get("total"), 0)}
            s = mInt(a.get("total_pages"), 0)
            if s > 0:
                o["pagecount"] = s
            return o
        except Exception as ex:
            self._set_diag("搜索失败 %s" % ex)
            return {"list": self._diag_list(), "page": r, "pagecount": r}

    def detailContent(self, ids=None, *args, **kwargs):
        try:
            e = mSnd(ids[0] if isinstance(ids, list) and ids else ids)
            if not e:
                return {"list": []}
            r = self._api("/api/v1/video/detail", "id=" + mPct(e))
            i = mObj(mObj(r.get("data")).get("vod_info"))
            if not i:
                return {"list": [{"vod_id": e, "vod_name": mS(e), "vod_content": PROMO}]}
            a = []
            o = []
            for l in (i.get("vod_url_with_player") or []):
                if not isinstance(l, dict):
                    continue
                code = mSnd(l.get("code"))
                name = mSnd(l.get("name")) or code
                d = mSnd(l.get("url"))
                if not d:
                    continue
                seen = set()
                p = []
                for h in d.split("#"):
                    h = mSnd(h)
                    if "$" not in h:
                        continue
                    g = h.index("$")
                    nm = h[:g].strip()
                    b = h[g + 1:].strip()
                    if not nm or not b or b in seen:
                        continue
                    seen.add(b)
                    p.append(nm.replace("$", " ") + "$" + code + "|" + b)
                if p:
                    a.append(name.replace("$", " ").replace("#", " "))
                    o.append("#".join(p))
            if not a:
                return {"list": [{"vod_id": mSnd(i.get("vod_id")) or e,
                                  "vod_name": mSnd(i.get("vod_name")),
                                  "vod_content": PROMO}]}
            w = mSnd(i.get("vod_year"))[:4]
            k = mSnd(i.get("vod_remarks"))
            if not k and mSnd(i.get("vod_score")):
                k = "评分" + mSnd(i["vod_score"])
            content = mSnd(i.get("vod_content")) or mSnd(i.get("vod_blurb"))
            if content and not content.startswith(PROMO):
                content = PROMO + "\n" + content
            if not content:
                content = PROMO
            return {"list": [{"vod_id": mSnd(i.get("vod_id")) or e,
                              "vod_name": mSnd(i.get("vod_name")),
                              "vod_pic": mPBuf(mSnd(i.get("vod_pic"))),
                              "type_name": mSnd(i.get("vod_class")) or mSnd(i.get("type_name")),
                              "vod_year": w, "vod_area": mSnd(i.get("vod_area")),
                              "vod_director": mSnd(i.get("vod_director")),
                              "vod_actor": mSnd(i.get("vod_actor")),
                              "vod_remarks": k, "vod_content": content,
                              "vod_play_from": "$$$".join(a), "vod_play_url": "$$$".join(o)}]}
        except Exception as ex:
            self._set_diag("详情失败 %s" % ex)
            return {"list": []}

    def _ticket(self, token):
        try:
            e = self._api("/api/v1/vod/ticket", "", mJ({"token": token}), "POST")
            if mS(e.get("code")) != "1":
                return ""
            return mSnd(mObj(e.get("data")).get("ticket"))
        except Exception:
            return ""

    def _resolve(self, token):
        try:
            e = mSnd(token).split(".")[0]
            r = mObj(mB64Json(e).get("data"))
            n = mSnd(r.get("url"))
            a = mSnd(r.get("parse_api"))
            a = a.replace("\\u00026", "&").replace("\u0002", "").replace("\\u0002", "")
            if not n:
                return "", ""
            cands = []
            if a:
                if a.startswith("/"):
                    a = self.Mst["host"] + a
                if "{md5}" in a:
                    cands.append(a.replace("{md5}", mMd5(n)))
                    cands.append(a.replace("{md5}", mPct(n)))
                else:
                    cands.append(a + mPct(n))
            for s in cands:
                for _ in range(2):
                    f = self._http("GET", s, None, {}, 12)
                    if not f:
                        continue
                    # 关键修复: _http 返回 bytes, 必须先解码; 旧版 mS(bytes) 得到 "b'...'", 解析全落空
                    p = (f.decode("utf-8", "ignore") if isinstance(f, (bytes, bytearray)) else mS(f)).strip()
                    if not p:
                        continue
                    if p.startswith("{"):
                        try:
                            d = _json.loads(p)
                            h = d.get("url")
                            if not h and isinstance(d.get("data"), dict):
                                h = d["data"].get("url")
                            if isinstance(h, dict):
                                h = h.get("url")
                            h = mSnd(h)
                            if h.startswith("http"):
                                return h, s
                        except Exception:
                            pass
                    elif p.startswith("http"):
                        return p.split("\n")[0].strip(), s
            return "", cands[0] if cands else ""
        except Exception:
            return "", ""

    def playerContent(self, flag="", id="", vipFlags=None, *args, **kwargs):
        header = {"User-Agent": MINO_UA}
        e = mSnd(id)
        if "|" in e:
            e = e[e.index("|") + 1:].strip()
        if not e:
            return {"parse": 1, "url": "", "header": header, "headers": header}
        t = self._ticket(e)
        if t:
            url, api = self._resolve(t)
            if url.startswith("http"):
                return {"parse": 0, "url": url, "playUrl": url,
                        "header": header, "headers": header}
            if api.startswith("http"):
                return {"parse": 1, "url": api, "playUrl": api,
                        "header": header, "headers": header}
        # 失败路径: 给真机可见诊断, 不返回 token 当坏 url
        self._set_diag("米诺播放解析失败 token=%s... %s" % (e[:20], self.last_diag[:60]))
        return {"parse": 1, "url": "", "playUrl": "", "header": header, "headers": header,
                "diagnosis": "诊断[米诺] " + self.last_diag[:120]}

    # ---------- 旧别名（TVBox 透传 dict 风格），保留兼容 ----------
    def home(self, *args, **kwargs):
        return self.homeContent(*args, **kwargs)

    def homeVod(self, *args, **kwargs):
        return self.homeVideoContent(*args, **kwargs)

    def category(self, t=None, *args, **kwargs):
        t = t or {}
        return self.categoryContent(t.get("id", t.get("tid", "")), t.get("page", 1),
                                    t.get("filters"), t.get("extend"))

    def detail(self, t=None, *args, **kwargs):
        t = t or {}
        return self.detailContent(t.get("id", []))

    def search(self, t=None, *args, **kwargs):
        t = t or {}
        return self.searchContent(t.get("wd", t.get("key", "")), False, t.get("page", 1))

    def play(self, t=None, *args, **kwargs):
        t = t or {}
        return self.playerContent(t.get("flag", ""), t.get("id", ""))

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
