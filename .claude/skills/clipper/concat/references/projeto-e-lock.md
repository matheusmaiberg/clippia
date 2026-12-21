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

0. **Backup datado primeiro (montagem nova, antes de abrir/editar):** com o projeto fechado, copie o documento salvo antes de tocar em qualquer coisa:
   ```powershell
   Copy-Item .\project.concat .\project.concat.bak-AAAA-MM-DD-HHmm
   ```
   (na pasta do projeto; um `.bak-…` por montagem — se esse nome já existir, ajuste o `HHmm`, nunca sobrescreva um backup anterior). É a rede contra “salvei lixo 2× seguidas”: restaurar = voltar esse arquivo, não reconstruir do zero.
1. **Frame de referência primeiro — a maioria vence:** antes de montar timeline nova, confira **as timelines já entregues do mesmo projeto** (`timeline_read` filtrado com `selectTimeline` — ver `leitura-timeline.md`) e copie o padrão **da maioria**, não de 1–2 quaisquer: no DC 002, C1–C6 entregues **sem efeito/grade contínuo nos crus** (scale **1,8 centralizado**, sem efeito) são o padrão; copiar a exceção como hábito foi o erro da C8 (20/12/2026). Exceção documentada só com **pedido explícito**: a grade `concat.adjust` da C7; scales **1,9–2,13** da C6 só quando o rosto sai do centro. Sem pedido explícito, vale a maioria.
2. `project_open({path})` — abre (ou confirma aberto).
3. `edit_apply({op:"selectTimeline", timelineId})` — seleciona a timeline de trabalho. Sem isso, leituras/edições podem cair na timeline errada.
4. Edições ficam **em memória** até `project_save`. Nada está no disco antes disso.
5. `project_save({path})` — grava o documento.
6. `project_close({path, save:true})` — fecha **e libera o lock**. `save:false` só quando você quer **descartar** edições ruins de propósito (ver recuperação abaixo).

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

O backup datado do item 0 (`project.concat.bak-AAAA-MM-DD-HHmm`) é o checkpoint padrão. Antes do primeiro save de um lote grande adicional (efeitos em lote, restyle de legenda, grade em vários clipes) sobre um projeto já aberto/editado, copie a pasta do projeto (ou renomeie o `project.concat` para um **novo** backup datado, sem sobrescrever o do item 0). Com o backup, “salvei lixo” vira **restauração**, não reconstrução do zero — e o undo que morre ao fechar/reabrir deixa de ser a única rede.
