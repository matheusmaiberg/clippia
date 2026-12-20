# Projeto e lock — abrir, salvar, fechar

## Índice
- Modo window vs headless
- Ciclo de vida (open → save → close)
- Fechar SEMPRE e verificar
- Recuperar de edição errada sem salvar lixo

## Modo window vs headless

`concat_version` diz `mcp.mode`:

- **`window`** (127.0.0.1:7420): o Concat aberto escreve `automation.json` (endereço+token — **nunca imprimir o token**, como qualquer segredo); o MCP passa pela janela. O agente **não pode** abrir o projeto que você está vendo na tela — ele está protegido para você não perder trabalho. Exportações fazem fila com as suas.
- **`headless`**: o MCP roda o motor sozinho, sem janela. Todo processo trava as pastas abertas (`concat.lock`, liberado no fechamento ou na morte do processo). Projeto aberto na janela é recusado aqui (aviso pede Automation + `--mcp window`), e a janela recusa projeto que o agente abriu.

Implicação prática: **enquanto o MCP está com o projeto aberto, você não usa o editor nele.** Por isso esta skill fecha sempre ao fim — não é cortesia, é liberar o lock.

**Projeto aberto na sua tela (modo `window`):** o agente não abre por cima. Plano B, nesta ordem: (1) avise e peça para fechar na tela; (2) aguarde/reagende a tarefa em vez de forçar; (3) **cópia do projeto** para edição headlessuna reconciliação declarada no relatório (copiar a pasta = outra pasta, outro lock); (4) se nada disso for viável, registre o bloqueio (projeto + timeline + o que faria) e pare. Nunca edite por outro processo enquanto a janela estiver com o projeto.

## Do momento ao projeto (entrada)

Sem projeto existente, o caminho é `project_create` → `media_import` → cortes. Regras:

1. **`project_create` com 1080×1920 explícito** (o default é 1920×1080 horizontal @30 — erro só aparece na fase 6). FPS = o do projeto de referência da campanha.
2. **Fonte:** `raw.mp4` × `edited.mp4` decidido por `documentos/fontes.yaml`/existência na campanha (nunca o `bruto` inteiro sem trim consciente). Tempos de legenda: `clippia words <ini> <fim> --campaign <c>` (alinhados), não só caracteres.
3. Cortes vêm do spec/`handoff` do Clippia (`units`/momento), não redigitados à mão.
4. **B-roll atravessa a ponte:** `clippia download-asset` grava no manifesto da campanha; quem leva ao projeto é `clippia assets-stage --to <projetoConcat> --sha/--query`. Flag `--no-describe` economiza a visão, mas `visual` fica vazio e a fase 3 perde a conferência `sensitive`/nome — decisão registrada no relatório.

## Ciclo de vida

0. **Frame de referência primeiro:** antes de montar timeline nova, leia **1–2 timelines já entregues do mesmo projeto** (`timeline_read` com `selectTimeline`) e copie o padrão delas (scale dos crus, efeitos, offset do card Editor, música). Não invente enquadramento/grade. Foi o erro nº1 da C8 (20/12/2026): montei do zero sem olhar C1–C6.
1. `project_open({path})` — abre (ou confirma aberto).
2. `edit_apply({op:"selectTimeline", timelineId})` — seleciona a timeline de trabalho. Sem isso, leituras/edições podem cair na timeline errada.
3. Edições ficam **em memória** até `project_save`. Nada está no disco antes disso.
4. `project_save({path})` — grava o documento.
5. `project_close({path, save:true})` — fecha **e libera o lock**. `save:false` só quando você quer **descartar** edições ruins de propósito (ver recuperação abaixo).

## Fechar SEMPRE — e verificar

Ao terminar qualquer tarefa (leitura, legenda, efeito, export):

1. Se editou: `project_save` antes.
2. `project_close({path, save:true})`.
3. Verifique o lock liberado: `project_get` deve retornar `notOpen`, ou `project_list` sem o projeto como aberto.
4. Reporte “fechado/desconectado” + caminho do projeto. Nunca termine a sessão com o projeto aberto sem avisar.

> Pedir pra fechar toda hora é o sintoma de que o agente esqueceu. A skill existe pra isso não precisar ser pedido: **fechar é o último passo do fluxo, sempre.**

## Recuperar de edição errada sem salvar lixo

Sintoma: legendas viraram “Your text”, camadas duplicadas, efeito na trilha errada.

1. **Não salve.** As edições ruins estão só em memória.
2. `project_close({save:false})` — descarta tudo que não foi salvo em disco.
3. `project_open` de novo — volta ao estado salvo (bom).
4. Refaça só o passo que quebrou, conferindo por `timeline_read`/`project_get` **antes** de salvar.

Se já salvou por engano: não invente undo em massa. Apague os clipes ruins (`clips_remove`), recrie do zero e salve só após conferir `preview_frame`.

## Checkpoint antes de lote arriscado

Antes do primeiro save de um lote grande (efeitos em lote, restyle de legenda, grade em vários clipes), copie a pasta do projeto (ou renomeie o `project.concat` para backup datado). Com o backup, “salvei lixo” vira **restauração**, não reconstrução do zero — e o undo que morre ao fechar/reabrir deixa de ser a única rede.
