# 3Tap para Linux (Asahi Linux / Wayland / X11)

Port nativo para Linux do [3Tap](https://github.com/dorayakito/3tap): roda na bandeja do sistema (KDE Plasma / GNOME / Wayland / X11) e converte toques de tres dedos no trackpad em **Enter/Return**.

## Recursos

- **Zero dependencias Python externas**: usa diretamente `/dev/input/event*` (Multitouch Protocol B) e `/dev/uinput` pela biblioteca padrao do Python.
- **Compatibilidade nativa com Wayland e X11**: sintetiza `KEY_ENTER` em nivel de kernel via teclado virtual `/dev/uinput`, funcionando em terminais, navegadores, IDEs e aplicativos Wayland/XWayland.
- **Bandeja do Sistema (KDE Plasma / Qt6)**: menu identico ao 3Tap de macOS, com ativar/pausar, status do trackpad, configuracao de permissoes com um clique (`pkexec`, sem precisar pressionar Enter no terminal) e opcao **Iniciar com o Sistema** (XDG Autostart).
- **Recuperacao apos suspensao**: monitora `PrepareForSleep` do `systemd-logind` via DBus para reconectar o trackpad automaticamente ao despertar.
- **Filtro inteligente de toque**: mesma logica do macOS (duracao entre 20ms e 350ms, deslocamento maximo de 6% do trackpad, ignorando gestos de 4+ dedos e arrastes).

## Instalacao

```bash
cd linux
chmod +x install.sh
./install.sh
```

Para iniciar:

- Procure **3Tap** no menu de aplicativos do KDE Plasma, ou execute `3tap` no terminal.
- Se as permissoes do trackpad ainda nao estiverem ativas, clique no icone `↵` na bandeja do sistema e clique em **Configurar Permissoes do Trackpad...** (abre o dialogo grafico de senha do KDE — nao precisa da tecla Enter).

## Dica para KDE Plasma (Toque para Clicar)

Se voce ativar **"Tocar para clicar"** nas configuracoes de Touchpad do KDE Plasma, verifique em **Configuracoes do Sistema > Mouse e Touchpad > Touchpad** a acao de clique com 3 dedos (por padrao, alguns sistemas mapeiam toque de 3 dedos para clique do botao do meio/colar). Se notar colagem indesejada ao dar 3 taps, desative o clique do meio por toque de 3 dedos ou mantenha "Tocar para clicar" desligado.

## Modo terminal (sem bandeja)

```bash
3tap --no-tray
```

Parametros opcionais:

- `--max-duration 0.35` — duracao maxima do toque em segundos (padrao: `0.35`)
- `--max-movement 0.06` — deslocamento maximo normalizado `[0..1]` (padrao: `0.06`)

## Testes

```bash
python3 -m unittest discover -s tests -v
```
