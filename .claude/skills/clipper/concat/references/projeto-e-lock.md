# Projeto e lock — abrir, salvar, fechar

## Modo window vs headless

`concat_version` diz `mcp.mode`:

- **`window`** (127.0.0.1:7420): o Concat aberto escreve `automation.json` (endereço+token — **nunca imprimir o token**); o MCP passa pela janela. O agente **não pode** abrir o projeto que você está vendo na tela — ele está protegido para você não perder trabalho. Exportações fazem fila com as suas.
- **`headless`**: o MCP roda o motor sozinho, sem janela. Todo processo trava as pastas abertas (`concat.lock`, liberado no fechamento ou na morte do processo). Projeto aberto na janela é recusado aqui, e a janela recusa projeto que o agente abriu.

**“window not serving the API” (error 10053):** app fechado ⇒ `concat_version`/`project_open` falham mesmo com o caminho certo → abrir o Concat e ligar **Settings > Automation** no app.

Implicação: **enquanto o MCP está com o projeto aberto, você não usa o editor nele.** Por isso esta skill fecha sempre ao fim — é liberar o lock, não cortesia.

**Projeto aberto na sua tela (modo `window`):** o agente não abre por cima. Plano B, nesta ordem: (1) avise e peça para fechar na tela; (2) aguarde/reagende em vez de forçar; (3) **cópia do projeto** para edição headless com reconciliação declarada no relatório; (4) registre o bloqueio (projeto + timeline + o que faria) e pare. Nunca edite por outro processo enquanto a janela estiver com o projeto.

## Do momento ao projeto (entrada)

Sem projeto existente: `project_create` → `media_import` → cortes.

1. **`project_create` com 1080×1920 explícito** (o default é 1920×1080 horizontal @30 — erro só aparece na fase 9). FPS = o do projeto de referência da campanha.
2. **Fonte:** `raw.mp4` × `edited.mp4` decidido por `documentos/fontes.yaml`/existência na campanha (nunca o `bruto` inteiro sem trim consciente). Tempos de legenda: `clippia words <ini> <fim> --campaign <c>` (alinhados), não só caracteres.
3. Cortes vêm do spec/`handoff` do Clippia (`units`/momento), não redigitados à mão.
4. **B-roll atravessa a ponte:** `clippia download-asset` grava no manifesto; quem leva ao projeto é `clippia assets-stage --to <projetoConcat> --sha/--query`. `--no-describe` economiza a visão, mas `visual` fica vazio e a fase 3 perde a conferência `sensitive`/nome — decisão registrada no relatório.

## Ciclo de vida

0. **Backup datado primeiro (montagem nova, antes de abrir/editar):** com o projeto fechado, copie o documento salvo:
   ```powershell
   Copy-Item .\project.concat .\project.concat.bak-AAAA-MM-DD-HHmm
   ```
   (um `.bak-…` por montagem — se o nome existir, ajuste o `HHmm`, **nunca sobrescreva um backup anterior**). Restaurar = voltar esse arquivo, não reconstruir do zero.
1. **Frame de referência — a maioria vence:** confira as timelines já entregues (`timeline_read` filtrado) e copie o padrão **da maioria**: DC 002 C1–C6 **sem efeito/grade contínuo nos crus** (scale **1,8 centralizado**) é o padrão; copiar a exceção como hábito foi o erro da C8. Exceção só com **pedido explícito** (grade `concat.adjust` da C7; scales 1,9–2,13 da C6 só quando o rosto sai do centro).
2. `project_open({path})` — abre (ou confirma aberto).
3. `edit_apply({op:"selectTimeline", timelineId})` — sem isso, leituras/edições podem cair na timeline errada.
4. Edições ficam **em memória** até `project_save`.
5. `project_save({path})` — grava o documento.
6. `project_close({path, save:true})` — fecha **e libera o lock**. `save:false` só para **descartar** edições ruins de propósito.

## Fechar SEMPRE — e verificar

Ao terminar qualquer tarefa (leitura, legenda, efeito, export): `project_save` (se editou) → `project_close{save:true}` → verificar lock liberado (`project_get` = `notOpen`, ou `project_list` sem o projeto aberto) → reportar “fechado/desconectado” + caminho. Nunca termine com o projeto aberto sem avisar. **Fechar é o último passo do fluxo, sempre.** Pausa em **gate humano** (brief aguardando decisão do usuário, ex.: tabelas de comparação da fase 1): fechar igual, **antes** de aguardar — é handoff, não fase automática (`fases.md` §Contrato); ao retomar, reabrir do estado salvo.

## Recuperar de edição errada sem salvar lixo

Sintoma: “Your text”, camadas duplicadas, efeito na trilha errada.

1. **Não salve.** As edições ruins estão só em memória.
2. `project_close({save:false})` — descarta tudo que não foi salvo.
3. `project_open` de novo — volta ao estado salvo (bom).
4. Refaça só o passo que quebrou, conferindo por `timeline_read`/`project_get` **antes** de salvar.

Se já salvou por engano: apague os clipes ruins (`clips_remove`), recrie do zero e salve só após conferir `preview_frame`. Não invente undo em massa.

## Checkpoint antes de lote arriscado

O backup do item 0 é o checkpoint padrão. Antes do primeiro save de um lote grande adicional (efeitos/restyle/grade em lote) sobre projeto já aberto/editado, copie a pasta (ou crie **novo** backup datado, sem sobrescrever o do item 0). Com backup, “salvei lixo” vira **restauração** — e o undo que morre ao fechar deixa de ser a única rede.
