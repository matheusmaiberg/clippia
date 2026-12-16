# Repurpose Instagram groufy.aceleradora → Menthality

Objetivo: reaproveitar conta Instagram `@groufy.aceleradora` como canal Menthality (clipes psicologia/comportamento, EN, audiência US/UK/AU), limpando grid antigo, trocando nome/@/bio/foto/link. Sem postar nada novo, sem DM, sem seguir/deixar de seguir.

Data: 2026-12-15. Execução via browser do usuário (Edge pareado, logado).

## Antes (inventário — registrado ANTES de qualquer alteração)

- Conta confirmada na tela: `groufy.aceleradora` (sidebar logada + perfil público). Trava de segurança OK.
- Nome de exibição: Groufy Aceleradora
- @ atual: groufy.aceleradora
- Bio visível: "🚀Aceleramos o crescimento de negócios e conquistamos clientes que levam o faturamento até a lua e seus concorrentes ao..." (truncada com "mais" no perfil)
- Link/site: groufy.com.br
- Localização: Rua Paraná, 3056 - Edifício Cima Executive Center - Andar 09 - Sala 904 - Cascavel - Paraná, Cascavel, Parana, Brazil 85810-010
- Contagens: 5 posts · 56 seguidores · 20 seguindo
- Foto: foto de perfil da Groufy (ver screenshot)
- Screenshot "antes": `%TEMP%\opencode\groufy-antes.png` — perfil público com foto circular Groufy, nome/@, contadores 5/56/20, bio truncada, endereço, link groufy.com.br, botões Editar perfil / Ver Itens Arquivados, abas Posts/Salvos/Marcados e grid com miniaturas de 2022.
- Highlights: nenhum destaque fixado visível no perfil (só botão "Novo").

### Posts do grid (5)

| # | Data | Tipo | Legenda (curta) | Link |
|---|---|---|---|---|
| 1 | 2022-06-29 | foto/carrossel | "Qualquer empresa que quer vender tem que trabalhar isso! 🤯 Quem não vende, não cresce..." (#growth #empresa...) | https://www.instagram.com/p/CfacTPsNje9/ |
| 2 | 2022-05-04 | foto/carrossel | "🎯 Avaliações são a prova social mais fácil de conseguir..." (#marketing #atendimento...) | https://www.instagram.com/p/CdI7yvrNkZk/ |
| 3 | 2022-04-26 | foto | sem legenda | https://www.instagram.com/p/Cc0h9druSnh/ |
| 4 | 2022-04-26 | foto | sem legenda | https://www.instagram.com/p/Cc0h7G2udRd/ |
| 5 | 2022-04-26 | foto | sem legenda | https://www.instagram.com/p/Cc0h4O9uyur/ |

Nenhum reels/vídeo no grid (todos `/p/`, videoCount=0).

## Assets da marca (passo 2)

- Nenhum logo/avatar Menthality local no repo (`clipping/content/assets`, `biblioteca`, `Cortes/**/identidade` sem match).
- Postiz (`postiz integrations:list`, grupo business): YouTube `@mentalhity` id cmxdxkzai0001qzarnzxskezm picture `https://postiz.control.suevich.com/uploads/2026/12/15/2109e42b373bcf3d4a32d086db2e765aa.jpg` (88x88); Facebook `mentalhity` picture `https://postiz.control.suevich.com/uploads/2026/12/12/dfbb10e81e0a31f5632136b9c45dda811.jpg` (200x200); TikTok `menthalithy` picture `.../2026/12/15/0ef8f3206b378d25e6f4513669715152.jpg`.
- Escolha: avatar do Facebook (200x200, maior) baixado e upscale Lanczos p/ 1080x1080 PNG (`%TEMP%\opencode\groufy\menthality-avatar-1080.png`), sem IA. Nota: grafia dos canais existentes é "Mentalhity/@mentalhity" e TikTok "menthalithy"; usuário pediu @ `menthality` (com h) — mantido como pedido.

## O que foi trocado

| Campo | Antes | Depois |
|---|---|---|
| @ username | groufy.aceleradora | **mantido** groufy.aceleradora (ver Bloqueios) |
| Nome de exibição | Groufy Aceleradora | Menthality (via Central de Contas, perfil 17841451752552043) |
| Bio | "🚀Aceleramos o crescimento de negócios e conquistamos clientes que levam o faturamento até a lua e seus concorrentes ao psicólogo. 👇 Clique." (141/150) | "Psychology & behavior clips 🧠 / New clips every week / Subscribe for daily psychology" (82/150) |
| Foto de perfil | foto Groufy | avatar Menthality do Facebook (Postiz, 200x200 → upscale 1080 PNG, sem IA) |
| Link/site | groufy.com.br | **mantido** groufy.com.br (ver Bloqueios) |
| Localização | Rua Paraná, 3056 - Cascavel/PR | mantida (fora do escopo; remover no app se quiser) |

## Posts apagados

5/5 posts do grid apagados um a um pela UI (⋯ → Excluir → confirmar "Excluir post?"): CfacTPsNje9, CdI7yvrNkZk, Cc0h9druSnh, Cc0h7G2udRd, Cc0h4O9uyur. Contador caiu 5→4→3→2→1→0 a cada deleção. Highlights: nenhum existia (só botão "Novo") — nada a remover.

## Bloqueios encontrados

- **Username `menthality` indisponível**: na Central de Contas, mensagem exata "Nome de usuário não disponível" (Concluir permaneceu desabilitado). Conforme instrução, NÃO forçado — handle mantido `groufy.aceleradora`. Alternativas (@mentalhity dos outros canais) não tentadas por instrução expressa.
- **Link não editável no desktop**: página Editar perfil mostra "Somente é possível editar os links no celular. Acesse o app do Instagram e edite seu perfil para alterar os sites na sua bio." Campo Site desabilitado. Pendente: no app, trocar groufy.com.br por https://www.youtube.com/@mentalhity.
- Nome: aviso "Você só pode alterar seu nome duas vezes em 14 dias." — não bloqueou (trocou na 1ª).
- Sem login/2FA/captcha em nenhum passo.

## Verificação (depois)

- Screenshot "depois": `%TEMP%\opencode\groufy-depois.png` — @groufy.aceleradora, nome Menthality, avatar Menthality novo, bio EN nova, 0 posts, 56 seguidores, 20 seguintes, grid vazio ("Quando você compartilhar fotos, elas aparecerão no seu perfil.").
- Contadores finais: 0 posts · 56 seguidores · 20 seguindo.
- Abas do browser abertas pelo subagente fechadas ao final.

## Pendências

- Conectar IG no grupo business do Postiz.
- Primeiro post (clipe Menthality).
- Submeter no Content Rewards depois do 1º post.
