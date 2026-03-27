#!/usr/bin/env python3
"""
Script de inicialização e configuração do sistema.
Use: python setup.py
"""
import os
import sys
import shutil

BASE = os.path.dirname(os.path.abspath(__file__))


def criar_env():
    env_file = os.path.join(BASE, '.env')
    example  = os.path.join(BASE, '.env.example')
    if not os.path.exists(env_file):
        shutil.copy(example, env_file)
        print("✓ Arquivo .env criado — edite as configurações LDAP!")
    else:
        print("  .env já existe, pulando.")


def criar_pastas():
    pastas = [
        os.path.join(BASE, 'static', 'icons'),
    ]
    for p in pastas:
        os.makedirs(p, exist_ok=True)
    print("✓ Diretórios verificados.")


def gerar_icone_placeholder():
    """Gera ícones PNG básicos caso não existam."""
    icon_192 = os.path.join(BASE, 'static', 'icons', 'icon-192.png')
    icon_512 = os.path.join(BASE, 'static', 'icons', 'icon-512.png')

    if os.path.exists(icon_192):
        print("  Ícones já existem, pulando.")
        return

    try:
        from PIL import Image, ImageDraw, ImageFont
        for size, path in [(192, icon_192), (512, icon_512)]:
            img = Image.new('RGB', (size, size), color='#1a5276')
            draw = ImageDraw.Draw(img)
            # Cruz de saúde estilizada
            pad = size // 4
            cross_w = size // 8
            # Horizontal
            draw.rectangle([pad, size//2 - cross_w//2, size - pad, size//2 + cross_w//2], fill='#ffffff')
            # Vertical
            draw.rectangle([size//2 - cross_w//2, pad, size//2 + cross_w//2, size - pad], fill='#ffffff')
            img.save(path, 'PNG')
        print("✓ Ícones PNG gerados.")
    except ImportError:
        # Cria PNG mínimo sem Pillow
        _png_minimo(icon_192)
        _png_minimo(icon_512)
        print("✓ Ícones placeholder criados (instale Pillow para ícones melhores).")


def _png_minimo(path):
    """Cria um PNG 1x1 azul como placeholder."""
    import struct, zlib
    def make_png(w, h, color_hex):
        r = int(color_hex[1:3], 16)
        g = int(color_hex[3:5], 16)
        b = int(color_hex[5:7], 16)
        raw = b'\x00' + bytes([r, g, b] * w)
        raw = raw * h
        compressed = zlib.compress(raw)
        def chunk(ctype, data):
            c = ctype + data
            return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xffffffff)
        ihdr = struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)
        return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', compressed) + chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(make_png(192, 192, '#1a5276'))


def criar_admin_local():
    """Cria/reseta senha do superadmin e admin local."""
    os.environ.setdefault('FLASK_APP', 'app.py')
    sys.path.insert(0, BASE)
    from app import create_app
    from models import db, Usuario
    from werkzeug.security import generate_password_hash

    app = create_app()
    with app.app_context():
        db.create_all()

        # ── SuperAdmin ──
        superadmin = Usuario.query.filter_by(username='superadmin').first()
        senha_sa = input("  Senha para o superadmin local (Enter = 'super123'): ").strip() or 'super123'
        if not superadmin:
            superadmin = Usuario(
                username='superadmin',
                nome_completo='SuperAdministrador Sistema',
                email='superadmin@guarapuava.pr.gov.br',
                perfil='superadmin',
                unidade_saude='Secretaria Municipal de Saúde',
            )
            db.session.add(superadmin)
        superadmin.senha_hash = generate_password_hash(senha_sa)

        # ── Admin (legado, mantido para compatibilidade) ──
        admin = Usuario.query.filter_by(username='admin').first()
        senha = input("  Senha para o admin local (Enter = 'admin123'): ").strip() or 'admin123'
        if not admin:
            admin = Usuario(
                username='admin',
                nome_completo='Administrador Sistema',
                email='admin@guarapuava.pr.gov.br',
                perfil='admin',
                unidade_saude='Secretaria Municipal de Saúde',
            )
            db.session.add(admin)
        admin.senha_hash = generate_password_hash(senha)

        db.session.commit()
    print("✓ SuperAdmin local configurado (usuário: superadmin).")
    print("✓ Admin local configurado (usuário: admin).")


def main():
    print("=" * 50)
    print(" SaúdeGRP — Setup")
    print("=" * 50)
    criar_env()
    criar_pastas()
    gerar_icone_placeholder()
    criar_admin_local()
    print()
    print("=" * 50)
    print(" Sistema pronto!")
    print(" Execute: python app.py")
    print(" Acesse:  http://localhost:5050")
    print("=" * 50)


if __name__ == '__main__':
    main()
