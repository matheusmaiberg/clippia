# Submit tray — ícone na bandeja do Windows (design curto)

## Intenção

A tarefa agendada de 2min roda `python.exe` (com console): cada disparo
pisca uma janela CMD na tela. O usuário quer o comportamento de
Discord/Cloudflare: um ícone na bandeja do Windows, visível, com o qual
ele controla o serviço — e **fechar o ícone para tudo**.

## Objetivos

- Zero janela de console usando o sistema (processo `pythonw`).
- Ícone na bandeja (system tray) com tooltip de status: última rodada,
  próximo envio agendado, pausado/rodando.
- Menu do ícone: Status, Rodar agora, Pausar/Retomar, Abrir log, Sair.
- **Sair encerra o loop junto** — fechar o ícone para a automação.
- O tray sobe sozinho no login do Windows.
- Saída de cada ciclo gravada em log legível (hoje, com a tarefa, a saída
  some no flash do CMD).

## Não-objetivos

- Vigiar/editar campanhas além da fila de submit já existente
  (`submit-queue --all-campaigns` segue sendo o dono do fluxo).
- Reinício automático se o processo morrer no meio da sessão (volta no
  próximo login, igual app de bandeja comum).
- Ícone desenhado à mão: gerado por código (PIL) — letra sobre fundo.

## Restrições / fatos

- `PIL` já instalado no Python 3.12 do usuário; `pystray` **não** —
  instalar `pystray` (+ dependência Windows que ele puxar) é parte da
  entrega e foi aprovado junto com a opção A.
- Com `pythonw`, `sys.stdout` pode ser `None`: todo ciclo roda com
  stdout/stderr redirecionados para o arquivo de log.
- Instância única: lock não-bloqueante (molde do lock da submit-queue);
  segundo tray sai nomeado no log em vez de duplicar ícone/loop.
- Crash-safety da fila não muda: o loop só chama o dono único
  `cmd_submit_queue` com `--all-campaigns --submit` a cada 120s, estado
  continua em disco (`submit_at`/`job.json`), nada em memória é verdade.

## Abordagens consideradas

- **A — Tray residente dono do loop (escolhida):** processo `pythonw`
  com thread de loop (120s) + ícone `pystray`. goals: sem flash, ícone
  manda em tudo, Sair para tudo. Custo: instalar `pystray`.
- B — Tarefa escondida (`pythonw`) + tray só liga/desliga: flash some,
  mas fechar o ícone **não** para a fila — contradiz o pedido.
- C — Só `pythonw` na tarefa atual: corrige o flash, nenhum ícone.
- D — Tray Win32 via `ctypes` puro: zero dependências, mas message
  pump/menu na mão é a parte mais frágil; `pystray` já resolve.

## Desenho (A)

- **Módulo novo** `app/factories/campaign/submittray.py` (mesma factory
  da fila; `main()` standalone: `pythonw -m factories.campaign.submittray`).
  Import do `pystray` preguiçoso (só em `main`) — importar o módulo não
  exige a lib, e o ciclo/estado são testáveis com runner fake.
- **Ciclo:** monta o `Namespace` equivalente a
  `--all-campaigns --submit`, chama `cmd_submit_queue_todas` capturando
  a saída; grava no log com timestamp; atualiza o estado exibido
  (último resultado, próximo `submit_at` scheduled, campanhas).
  Erro de ciclo = logado nomeado, loop continua (fila é stateless).
- **Espera:** `threading.Event.wait(120)` em fatias — Pausar faz o ciclo
  virar no-op logado; Rodar agora acorda na hora; Sair acorda e encerra.
- **Ícone:** imagem PIL 64×64 (fundo escuro, "C" claro; ponto laranja
  quando pausado — troca de imagem ao pausar/retomar via `icon.icon=`).
  Tooltip (`icon.title`) = status resumido de 1 linha.
- **Menu:** Status (texto, atualiza), Rodar agora, Pausar/Retomar,
  Abrir log (`os.startfile` no log), Sair.
- **Log:** `<repo>/.cache/clippia/submit-tray.log` (append, 1 bloco/ciclo).
- **Arranque:** tarefa do Agendador **no logon**, ação `pythonw.exe -X utf8
  -m factories.campaign.submittray`, cwd `app/`, sem repetição. A tarefa
  de polling de 2min é **removida** na troca (senão dois donos do loop).
- **Instância única:** `<repo>/.clippia/submit-tray.lock` via molde
  `_adquirir_lock_fila` de `submitqueue`; ocupado = sai com log nomeado.

## Verificação

- Testes (fake-first): ciclo chama runner 1x e grava log+estado; pausado
  não chama; erro do runner é logado sem exceção; espera responde a
  evento (rodar agora/sair) sem dormir os 120s.
- Smoke real: `--once` imprime o ciclo idle (due=0 hoje) exit 0;
  processo `pythonw` vivo com lock; primeira linha no log.
- Agendador: polling `Clippia SubmitQueue` removido; logon
  `Clippia SubmitTray` Ready; disparar uma vez e conferir processo+log.

## Fora do desenho (builder decide)

- Nome exato das strings de menu/tooltip e do desenho do ícone.
- Rotação/limite do arquivo de log (hoje: append simples).
