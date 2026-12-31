# Editor DesenhoFanart | Contexto para continuar o desenvolvimento

Revisão inicial em [v0.9.8](https://github.com/fdavi266-arch/editor-desenhoefanart/tree/v0.9.8), commit d3afa6a. Ao retomar, confira VERSION e as mudanças posteriores a essa tag. Este registro reúne o código e o relato trazido da conversa anterior.

## Gravações e prioridades permanentes

O usuário grava pelo celular em **HD a 30 fps**. Usar esse perfil como referência nos testes dos dois modos. Conferir as dimensões do arquivo ao calcular recortes e zoom. A exportação em Full HD não recupera detalhes ausentes na gravação.

- **Gratuidade** — manter todos os recursos utilizáveis sem pagamento e respeitar as cotas gratuitas dos serviços externos.
- **Fluidez da caneta** — conferir se o traço permanece contínuo após acelerar o vídeo e nos pontos de corte.
- **Desempenho** — acompanhar a resposta da interface e o tempo de análise, prévia e exportação.
- **Qualidade final** — verificar a nitidez das linhas no vídeo exportado, especialmente nas aproximações.
- **Cortes inteligentes** — remover pausas sem perder traços importantes ou quebrar a progressão do desenho.

## Versão 0.9.15 | Enquadramento vertical

Abertura narrativa nos dois modos. camera908 grava field915 em frações da fonte após o recorte escolhido. Usa a definição local estimada na 0.9.14 e a trajetória da ponta. Mantém uma escala por cena e limita a câmera para proteger os traços confiáveis. labframe901 redimensiona sem distorcer e centraliza a imagem com faixas quando necessário. Planos antigos com ratio continuam válidos. Gerar nova abertura e nova prévia para usar o ajuste.

Critério inicial de qualidade para saída de 1080 px de largura. Quando houver resolução suficiente, manter pelo menos 540 a 640 px de largura original na abertura, conforme a definição estimada. Num HD horizontal nítido com recorte de 540 × 720, o vídeo ocupa 75% da altura vertical e a ampliação é de 2×. Em fontes menores não há garantia de nitidez. Não há restauração de detalhes perdidos.

No timelapse centralizado sem pares, stable600 considera a resolução original e os limites estáveis do desenho nas amostras. A largura mínima relativa é 66%, com piso de 540 px quando as dimensões estão disponíveis. Não substitui cortes manuais. Em pares digitais a divisão 65/35 permanece e phone915 limita a perda de campo da câmera inferior a cerca de 20% por eixo, com faixas laterais se necessário. Sem novas chamadas ao Gemini.

test_frame915.py mede geometria, cobertura vertical, centralização, recorte manual, câmera vertical e leitura de plano antigo. Validar no celular o equilíbrio entre faixas, tamanho do desenho e definição em vídeos reais.

## Versão 0.9.14 | Primeiros dois segundos da abertura narrativa

Nos dois modos, ao gerar a abertura, o editor compara as posições de corte dentro de cada amostra que pode compor os primeiros 60 quadros. A decisão final ainda exige uma sequência viável. As marcações da voz, a ordem dos arquivos, os filtros de contato e a prioridade entre literal, temática e destaque continuam valendo. Não há alteração em aberturas já aplicadas, no timelapse ou no codificador.

Em editor.py, detail914 mede contraste de bordas perto da ponta nos quadros reduzidos já disponíveis. opening914 e window908 usam pesos experimentais de 30 para impacto (traço persistente, visibilidade e contato), 25 para movimento, 20 para definição local e 10 para margem do enquadramento. sequence907 considera até 15 para relação narrativa e dá maior importância à primeira cena. Há penalidade por início parado, desempates e ajustes de progressão. A análise a 10 Hz estima movimento e nitidez, sem garantia de ação no primeiro quadro. Mantém os limites de uso do Gemini.

Testar com test_story905.py em HD 1280 × 720 a 30 fps sintético. Inclui pausa inicial, ponta parada, salto, margem, contraste, segundo corte e preservação de trecho futuro. Conferir depois no celular se o traço já aparece no primeiro instante e se a mão encobre o desenho. Comparar retenção no TikTok Studio aos 1, 2 e 5 segundos em várias publicações. A influência na retenção ainda não foi medida.

## Versão 0.9.13 | Falta de cortes em ordem

O print de “até que decidiu” indica falta de sequência cronológica compatível com as etapas do desenho. Se a abertura online falhar mesmo com destaques, plan907 tenta unir a fala sem alvo a uma vizinha. Para introduções de até seis segundos com falas sem alvo antes da última, pode usar duas cenas de até três segundos. A divisão visual pode cair dentro da fala abstrata. Não altera narração ou legendas. A revisão continua usando os trechos efetivamente mostrados. As sugestões salvas permanecem associadas às falas originais.

Validar no PC do usuário o novo aviso “Cena compartilhada” e a qualidade dos cortes. Mesmo com menos cortes, a geração exige traços válidos e ordem compatível.

## Versão 0.9.12 | Destaques visuais nos dois modos

Na abertura com Gemini, a prioridade é manter o máximo de alvos literais, depois usar alternativas temáticas e só então preencher lacunas com destaques visuais. direct905 pede até oito IDs de destaque na chamada existente. sequence907 combina a preferência do Gemini com a qualidade do traço, a visibilidade e a progressão da montagem. Mesmo sem IDs sugeridos, pode avaliar outros trechos identificados. A versão da chave de associação mudou para 912.

A tabela identifica a substituição como Destaque visual. verify906 dispensa a relação com a fala apenas nesses cortes e continua avaliando a ação no detalhe mostrado. Os limites de busca e revisão permanecem iguais. Se faltarem amostras válidas ou a revisão rejeitar a sequência após nova tentativa, manter a montagem anterior. A seleção puramente local continua inalterada.

O teste usa Gemini simulado, com cabelo no lugar de espada, prioridade temática e exclusão de recorte rejeitado. Pendente conferir a escolha na gravação HD a 30 fps do Kenshin e o desempenho no computador do usuário.

## Versão 0.9.11 | Alternativas temáticas nos dois modos

Quando não houver uma sequência literal válida, aproveitar outro detalhe que transmita a ação ou emoção da fala. direct905 solicita até cinco IDs alternativos por alvo na mesma chamada ao Gemini. A mudança na chave de cache renova a direção na primeira geração online. plan907 tenta primeiro a montagem literal, o ajuste de corte e a busca adicional disponível. Depois, sequence907 maximiza o número de correspondências literais e desempata pela qualidade e pela preferência do Gemini. As restrições de contato, duração, ordem e estágio permanecem ativas.

A tabela da prévia identifica cada substituição e verify906 avalia o traço mostrado e a relação com a fala. Se não houver alternativa válida, preservar a montagem aplicada. Sem Gemini, a seleção local continua como antes. O limite de chamadas permanece igual, mas uma abertura que antes parava por falta do elemento agora pode chegar à etapa de revisão, que usa cota.

Validar no Kenshin real se a prévia mostra a espada ou uma alternativa coerente. O teste sintético usa Punho, rejeita ausência de contato e confirma prioridade da espada recuperada na busca. Conferir o aviso de revisão antes de aplicar.

## Versão 0.9.10 | Reconhecimento na abertura dos dois modos

O novo print após a 0.9.9 mostra “nenhum traço identificado com nitidez”. Na tentativa que falhou, nenhum candidato passou pela combinação de identificação, elegibilidade e exclusões da revisão. A mensagem antiga não distingue essas causas. Confirmar o novo diagnóstico com a gravação real antes de ajustar filtros.

Na mesma chamada de direção, direct905 pede ao Gemini uma expressão literal por fala e até quatro equivalentes por alvo. Target910 usa o texto e os equivalentes sem depender da lista local. A lista continua disponível para a associação local. As sugestões anteriores à mudança são recalculadas na primeira direção online. O áudio fica local. A busca complementar usa menções nas evidências para procurar amostras próximas, sem aceitar a menção como prova de contato. Não houve aumento no limite de chamadas ou de amostras. A cota depende do provedor.

Testes com respostas simuladas incluem termos compostos, nomes em outros idiomas, símbolos, rejeição de alvos inventados, corte da lâmina e mensagens distintas para falhas de seleção. Ainda é preciso conferir as respostas reais do Gemini, tempo de processamento e cobertura das amostras no PC. Uma fala com vários elementos recebe um alvo principal.

## Correção 0.9.9 nos dois modos

Reproduzido com dados sintéticos do roteiro do Kenshin. Um contato de 1 s ficava abaixo dos 78% exigidos para uma fala de 1,5 s. Se a seleção normal falhar, plan907 tenta prolongar a cena anterior sem alvo específico até a primeira menção do objeto (inclusive sinônimos), com limite de 15 quadros. No teste, o corte passa do quadro 135 ao 146 em “lâmina”. Voz, legendas, duração total e critérios de contato e ordem permanecem iguais. A busca adicional prioriza trechos vizinhos ao alvo dentro do orçamento existente. O aviso distingue nitidez, duração e ordem.

Ainda é preciso validar o material real. Se persistir, registrar a parte entre parênteses no novo aviso. Não há confirmação de que o caso reproduzido foi o único motivo do print.

## Relato original

O caso em aberto é a abertura narrativa do desenho do Kenshin. O print mostra “Sem sequência de traços nítidos em ordem para ‘espada’. Mantive a montagem anterior.” Ainda falta confirmar a versão instalada quando isso aconteceu, o modo usado e o resultado com as gravações originais. A opção de Gemini marcada no print indica consentimento na interface. Só ela não confirma que o reconhecimento terminou com sucesso.

O objetivo é mostrar a ação de desenhar o detalhe no instante da fala. Para “virar a lâmina da própria espada”, conferir se a ponta trabalha na lâmina durante a frase. Ver a espada pronta ao fundo não basta. Preservar a ordem do desenho, a fluidez da caneta, os cortes inteligentes e o enquadramento sem saltos nos dois modos.

## Como o aplicativo funciona

Editor portátil para Windows x64. O usuário cria um projeto, organiza gravações e recortes, prepara roteiro e voz, sincroniza legendas, escolhe a abertura, revisa a prévia e exporta o vídeo vertical em MP4, 9:16, 1080 × 1920 a 30 fps.

- **Tradicional** trabalha com os vídeos do desenho. **Digital** também admite pares de gravações sincronizadas. O modo fica no projeto. Conferir os vínculos antes de trocar de modo.
- **index.html** contém a interface, os estilos e o JavaScript. Comece por send, pelas ações da tela e pela leitura de estado. O painel da narrativa usa story905.
- **editor.py** controla o servidor HTTP local, Handler, projetos, tarefas, gravações, narração, sincronização, Drive e Gemini. Procure newproject, saveproject, MediaResolver, pairs531 e render533 para seguir o caminho dos arquivos até a montagem.
- **engine.py** processa os quadros com NumPy e FFmpeg. Compose534 participa da composição digital. preview526, render601, export e _export ajudam a localizar geração de prévias, abertura e saída final. Há caminhos de GPU e nova tentativa em CPU.
- **Dados locais** ficam sob up.STORE, incluindo projetos.json, narracoes, miniaturas e proxies611. Cópias leves podem alimentar a prévia. Conferir a disponibilidade dos originais antes de diagnosticar problemas de mídia. O módulo updates é importado pelo editor e não está nesta árvore. O clone isolado não contém todo o ambiente portátil.

## Caminho da abertura narrativa em editor.py

1. A interface exige projeto ativo com gravações, roteiro, voz sincronizada e imagem final. phrases905 usa os tempos das legendas e procura a apresentação, como “Hoje eu tô desenhando…”, nos primeiros 12 segundos. Ela marca a passagem ao timelapse.
2. run905 consulta a prévia e a análise em cache. run902 e collect902 preparam amostras. A seleção local por movimento tem limitações para nomear detalhes. Com reconhecimento disponível, direct905 pode sugerir associações. make905 reaproveita sugestões compatíveis em matches905.
3. targets906 identifica os elementos pedidos. fits906 verifica a correspondência. eligible907 avalia estágio, visibilidade, rastreamento e evidência de tinta. window908 cruza seis intervalos de meio segundo com posições a cada décimo de segundo para localizar o contato. camera908 calcula o movimento da câmera.
4. sequence907 escolhe a combinação para todas as falas. O estágio não pode retroceder. É preciso avançar na ordem dos vídeos ou, no mesmo vídeo, separar o início das amostras por pelo menos 90 quadros (3 s). Se nenhuma combinação chegar à fala atual, surge Sequence907. Uma escolha anterior pode impedir o encaixe da espada.
5. plan907 pode buscar amostras adicionais com search906 quando a busca remota está ativa e ainda não há amostras extras. preview900 gera a prévia. verify906 pode rejeitar cortes e provocar uma nova seleção. Uma falha de comunicação pode deixar a prévia sem conferência. Ler o aviso antes de aplicar.
6. Gerar deixa a proposta em story905. A ação use905 confere projeto e identificação da prévia, salva impact900 e ajusta a duração da introdução. Depois, gerar a prévia completa. Preservar a montagem já aplicada quando uma tentativa falhar.

## Próxima investigação do Kenshin

- Confirmar versão, modo, ordem dos vídeos, momento da fala e em qual arquivo e segundo a espada é desenhada. Conferir se o traço real vem depois das cenas anteriores.
- Se o aviso persistir, contar candidatos por etapa em sequence907. Separar ausência de amostras, rótulo incompatível, pouca evidência de traço, janela sem contato e ausência de predecessor válido. Conferir também se houve busca adicional ou rejeição na revisão. A causa específica segue em aberto.
- Reproduzir o caso em test_story905.py antes de ajustar os filtros. Incluir um trecho com espada já pronta, um com contato real e um com contato fora de ordem. Conferir a montagem anterior após falha e comparar prévia e exportação nos dois modos.
- Validar no PC do usuário o tempo de análise, o enquadramento, a suavidade e a sincronização com os vídeos originais. Evitar novas chamadas desnecessárias ao Gemini.

## Privacidade e custos

Preservar a opção local e o uso dentro da cota gratuita. A disponibilidade e os limites dependem da conta e do modelo. Na abertura online, a confirmação autoriza textos das falas iniciais, descrições, referência final, amostras visuais e quadros da prévia. O áudio dessa análise fica no PC. A geração de voz é uma operação separada. Não registrar chaves, tokens, arquivos de credenciais ou mídia pessoal no repositório.

## Testes e publicação

Na revisão da v0.9.8 passaram a compilação dos módulos Python, a verificação de sintaxe do JavaScript embutido e o teste abaixo em Linux com NumPy e FFmpeg.

~~~sh
python -m py_compile editor.py engine.py
sed -n '/^<script>$/,/^<\/script>/p' index.html | sed '1d;$d' | node --check
python test_story905.py
~~~

O teste usa mídia sintética, substitui updates e simula respostas do Gemini. Nos dois modos produziu 180 quadros de prévia e 300 na exportação do exemplo. Esses valores são específicos do teste. Na revisão 0.9.9 foram executados test_story905.py, test_visual902.py, test_tip903.py e test_tip904.py. A suíte completa não foi executada. Para mudanças relacionadas, consultar test_visual902.py, test_tip903.py, test_tip904.py, test_sync603.py, test_pairs537.py e os testes de interface em JavaScript.

Histórico recente das aberturas — 0.9.5 introduziu a narrativa sincronizada, 0.9.6 acrescentou busca e revisão, 0.9.7 passou a selecionar a sequência em conjunto e 0.9.8 refinou o instante do traço e a câmera.

O fluxo .github/workflows/publicar.yml dispara em push na main que altere VERSION ou por execução manual. Valida sintaxe e chama sign.cjs para assinar o manifesto de editor.py, engine.py e index.html usando EDITOR_SEED. Publica os arquivos na release da versão. Uma alteração isolada neste documento não dispara a publicação.

Ao encerrar uma etapa, atualizar a base revisada, a decisão tomada, os testes realizados e o próximo caso pendente. Distinguir o que foi observado no PC do que foi simulado.
