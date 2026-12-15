# 3Tap

Utilitario leve e nativo para **macOS** e **Linux** (incluindo Asahi Linux / Wayland / X11) que roda na barra de menus / bandeja do sistema e converte toques de tres dedos no trackpad no comando Enter/Return.

---

## Recursos

- **Execucao em Segundo Plano**: Opera exclusivamente na barra de menus (macOS `LSUIElement`) ou na bandeja do sistema (Linux Qt6/PySide6), sem ocupar espaco no Dock ou na barra de tarefas.
- **Deteccao Precisa de Gestos**:
  - **macOS**: Integra-se diretamente a API nativa privada `MultitouchSupport` para capturar eventos de contato no trackpad (integrado ou Magic Trackpad).
  - **Linux**: Le eventos Multitouch Protocol B diretamente de `/dev/input/event*` (evdev) e sintetiza `KEY_ENTER` em nivel de kernel via `/dev/uinput`, funcionando em Wayland e X11 sem dependencias Python externas.
- **Filtro Inteligente de Toque**: Aplica validacao de duracao maxima (`20ms` a `350ms`) e deslocamento espacial maximo (`6%` do trackpad) para diferenciar toques intencionais de gestos de rolagem, zoom, arraste ou gestos com 4+ dedos.
- **Persistencia e Resiliencia**: Suporte a inicializacao automatica no login (`SMAppService` no macOS, XDG Autostart no Linux), protecao contra instancias duplicadas e recuperacao automatica apos repouso/despertar.

---

## macOS

### Requisitos (macOS)

- macOS 13.0 (Ventura) ou superior
- Apple Silicon ou Intel
- Xcode Command Line Tools (`swiftc` e `clang`)

### Compilacao e Instalacao Local (macOS)

1. Compilar:

```bash
chmod +x build.sh
./build.sh
```

O script ira compilar os modulos nativos, criar o pacote `3Tap.app` e assinar o bundle localmente via `codesign`.

2. Instalar no Sistema:

```bash
cp -R 3Tap.app /Applications/
open /Applications/3Tap.app
```

### Configuracao de Persistencia (macOS 13+)

Use a opcao **Iniciar com o Sistema** no menu do 3Tap. No macOS 13 ou superior, o aplicativo usa `SMAppService`.

Nao mantenha simultaneamente um LaunchAgent manual com o mesmo identificador, pois isso pode iniciar duas copias. Se voce configurou a versao antiga manualmente, remova o arquivo do 3Tap em `~/Library/LaunchAgents` e encerre o servico correspondente com o `launchctl`.

Para versoes antigas do macOS, o aplicativo ainda pode usar um LaunchAgent como fallback. Nao crie esse arquivo manualmente no macOS 13+.

### Permissoes do Sistema (macOS)

Para sintetizar eventos de teclado (`CGEvent`), o macOS requer autorizacao de Acessibilidade:

1. Abra **Ajustes do Sistema > Privacidade e Seguranca > Acessibilidade**.
2. Habilite a permissao para o **3Tap**.

---

## Linux (Asahi Linux / Fedora / KDE / GNOME / Wayland / X11)

Consulte tambem [linux/README.md](linux/README.md) para detalhes completos.

### Requisitos (Linux)

- Linux com kernel suportando `evdev` e `uinput` (Wayland ou X11)
- Python 3.10+
- `PySide6` para o icone na bandeja do sistema (opcional; tambem suporta modo terminal `--no-tray`)

### Instalacao (Linux)

```bash
cd linux
chmod +x install.sh
./install.sh
```

O instalador configura o comando `3tap`, o atalho no menu de aplicativos e a regra udev `70-3tap.rules` (via `pkexec` ou `sudo`) para liberar leitura do trackpad e escrita em `/dev/uinput` ao usuario da sessao ativa, com efeito imediato e sem precisar reiniciar.

Para abrir o app:

- Procure **3Tap** no menu de aplicativos, ou execute `3tap` no terminal.
- Use a opcao **Iniciar com o Sistema** no menu da bandeja para criar/remover o autostart XDG em `~/.config/autostart/3tap.desktop`.

---

## Integracao Continua e Releases (GitHub Actions)

O projeto conta com uma esteira de automacao configurada em `.github/workflows/build-and-release.yml`:

- **Validacao de Build e Testes**: Compila o app macOS (`macos-latest`) e executa a suite de testes Linux (`ubuntu-latest`) a cada push ou pull request na branch `main`.
- **Geracao de Artefatos**: Gera `3Tap.zip` (macOS) e `3Tap-linux.tar.gz` (Linux).
- **Publicacao de Release**: Ao criar e enviar uma tag de versao (ex: `git tag v1.1.0 && git push origin v1.1.0`), a Action compila/empacota ambas as plataformas e publica uma nova Release no repositorio com os dois arquivos anexados.

---

## Licenca

Este projeto e disponibilizado sob a licenca [MIT](LICENSE).
