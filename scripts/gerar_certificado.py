"""Gera certificado local (CA + servidor) para usar a câmara do telemóvel via HTTPS.

Cria em `data/certs/`:
  - ca.key / ca.crt        -> Autoridade Certificadora local (instalar no telemóvel)
  - server.key / server.crt -> Certificado do servidor assinado pela CA local

O certificado do servidor inclui os IPs locais da máquina (Wi-Fi, etc.) para
que o browser do telemóvel confie na ligação `https://<IP>:8443`.
"""
from __future__ import annotations

import argparse
import datetime
import ipaddress
import socket
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

BASE_DIR = Path(__file__).resolve().parent.parent
CERTS_DIR = BASE_DIR / "data" / "certs"

CA_KEY_PATH = CERTS_DIR / "ca.key"
CA_CERT_PATH = CERTS_DIR / "ca.crt"
SERVER_KEY_PATH = CERTS_DIR / "server.key"
SERVER_CERT_PATH = CERTS_DIR / "server.crt"


def _ips_locais(extras: list[str] | None = None) -> list[str]:
    ips: set[str] = {"127.0.0.1"}
    try:
        hostname = socket.gethostname()
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    # IP da interface usada para sair para a rede (normalmente Wi-Fi/Ethernet).
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    for extra in extras or []:
        try:
            ips.add(str(ipaddress.ip_address(extra.strip())))
        except ValueError:
            print(f"[aviso] IP inválido ignorado: {extra}")
    return sorted(ip for ip in ips if not ip.startswith("169.254."))


def _nome_comum(cn: str) -> x509.Name:
    return x509.Name(
        [
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Rui - Assistente de Loja"),
            x509.NameAttribute(NameOID.COMMON_NAME, cn),
        ]
    )


def _criar_ca() -> tuple[rsa.RSAPrivateKey, x509.Certificate]:
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    agora = datetime.datetime.now(datetime.timezone.utc)
    nome = _nome_comum("Rui Assistente de Loja - CA Local")
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - datetime.timedelta(days=1))
        .not_valid_after(agora + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(chave.public_key()),
            critical=False,
        )
        .sign(chave, hashes.SHA256())
    )
    CERTS_DIR.mkdir(parents=True, exist_ok=True)
    CA_KEY_PATH.write_bytes(
        chave.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    CA_CERT_PATH.write_bytes(certificado.public_bytes(serialization.Encoding.PEM))
    return chave, certificado


def _carregar_ca() -> tuple[rsa.RSAPrivateKey, x509.Certificate] | None:
    if not (CA_KEY_PATH.exists() and CA_CERT_PATH.exists()):
        return None
    chave = serialization.load_pem_private_key(CA_KEY_PATH.read_bytes(), password=None)
    certificado = x509.load_pem_x509_certificate(CA_CERT_PATH.read_bytes())
    return chave, certificado


def gerar(forcar_nova_ca: bool = False, ips_extra: list[str] | None = None) -> list[str]:
    CERTS_DIR.mkdir(parents=True, exist_ok=True)
    ca = None if forcar_nova_ca else _carregar_ca()
    if ca is None:
        ca_chave, ca_cert = _criar_ca()
    else:
        ca_chave, ca_cert = ca

    ips = _ips_locais(ips_extra)
    nomes_dns = {"localhost", socket.gethostname()}
    san = [x509.DNSName(nome) for nome in sorted(nomes_dns) if nome]
    san += [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ips]

    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    agora = datetime.datetime.now(datetime.timezone.utc)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(_nome_comum("Rui Assistente de Loja"))
        .issuer_name(ca_cert.subject)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora - datetime.timedelta(days=1))
        .not_valid_after(agora + datetime.timedelta(days=397))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=True,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_chave.public_key()),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(chave.public_key()),
            critical=False,
        )
        .sign(ca_chave, hashes.SHA256())
    )
    SERVER_KEY_PATH.write_bytes(
        chave.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    SERVER_CERT_PATH.write_bytes(certificado.public_bytes(serialization.Encoding.PEM))
    return ips


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera certificado HTTPS local do Rui.")
    parser.add_argument(
        "--nova-ca",
        action="store_true",
        help="Cria uma nova CA local (o telemóvel terá de instalar o novo ca.crt).",
    )
    parser.add_argument(
        "--ip",
        action="append",
        default=[],
        help="IP adicional da máquina a incluir no certificado (pode repetir).",
    )
    args = parser.parse_args()

    ips = gerar(forcar_nova_ca=args.nova_ca, ips_extra=args.ip)
    print()
    print("[Rui] Certificado HTTPS gerado em data/certs/")
    print(f"[Rui] CA para instalar no telemovel: {CA_CERT_PATH}")
    print("[Rui] No telemovel (mesma rede Wi-Fi), abra um destes enderecos:")
    for ip in ips:
        if ip.startswith("127."):
            continue
        print(f"        https://{ip}:8443")
    print("        https://localhost:8443  (apenas neste PC)")
    print("[Rui] Para descarregar a CA no telemovel, abra /ca.crt nesse endereco.")
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
