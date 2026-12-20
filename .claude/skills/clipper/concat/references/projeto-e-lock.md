# Projeto e lock — abrir, salvar, fechar

## Índice
- Modo window vs headless
- Ciclo de vida (open → save → close)
- Fechar SEMPRE e verificar
- Recuperar de edição errada sem salvar lixo

## Modo window vs headless

`concat_version` diz `mcp.mode`:

- **`window`** (127.0.0.1:7420): o Concat aberto escreve `automation.json` (endereço+token); o MCP passa pela janela. O agente **não pode** abrir o projeto que você está vendo na tela — ele está protegido para você não perder trabalho. Exportações fazem fila com as suas.
- **`headless`**: o MCP roda o motor sozinho, sem janela. Todo processo trava as pastas abertas (`concat.lock`, liberado no fechamento ou na morte do processo). Projeto aberto na janela é recusado aqui (aviso pede Automation + `--mcp window`), e a janela recusa projeto que o agente abriu.

Implicação prática: **enquanto o MCP está com o projeto aberto, você não usa o editor nele.** Por isso esta skill fecha sempre ao fim — não é cortesia, é liberar o lock.

**Projeto aberto na sua tela (modo `window`):** o agente não abre por cima. Plano B, nesta ordem: (1) avise e peça para fechar na tela; (2) se não puder esperar, registre o bloqueio no relatório (projeto + timeline + o que faria) e **não** force outro caminho; nunca edite por outro processo enquanto a janela estiver com o projeto.

## Ciclo de vida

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
