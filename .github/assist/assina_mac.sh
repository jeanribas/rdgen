#!/usr/bin/env bash
# ASSIST: assina o .app da marca com o certificado da ASSIST. A permissao do macOS (Acessibilidade, Monitoramento de
# Entrada) fica presa a assinatura: com ad-hoc ela muda a cada compilacao e a pessoa teria de liberar tudo de novo.
# Uso: assina_mac.sh <App.app>. Exige ASSIST_MAC_P12_BASE64 e ASSIST_MAC_P12_SENHA (vindos de secrets) e RUNNER_TEMP.
# Nao volta para ad-hoc: se algo faltar ou nao bater, falha.
set -euo pipefail

erro() {
  echo "::error::assina_mac.sh: $1"
  exit 1
}

app="${1:-}"
[ -n "$app" ] && [ -d "$app" ] || erro "informe o .app a assinar"
[ -n "${ASSIST_MAC_P12_BASE64:-}" ] && [ -n "${ASSIST_MAC_P12_SENHA:-}" ] \
  || erro "faltam os segredos ASSIST_MAC_P12_BASE64 e ASSIST_MAC_P12_SENHA"
[ -n "${RUNNER_TEMP:-}" ] || erro "RUNNER_TEMP nao definido (o script so roda no runner do GitHub)"

aqui="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
arquivo_sha1="$aqui/mac-certificado.sha1"
[ -f "$arquivo_sha1" ] || erro "falta $arquivo_sha1 (sha1 do certificado da ASSIST); sem ele nao assina"
# sha1 em minuscula, sem espacos: e assim que o codesign mostra no requisito
esperado="$(tr -d '[:space:]' < "$arquivo_sha1" | tr 'A-F' 'a-f')"
[ -n "$esperado" ] || erro "$arquivo_sha1 esta vazio"

p12="$RUNNER_TEMP/assist-marca-$$.p12"
chaveiro="$RUNNER_TEMP/assist-marca-$$.keychain-db"
senha_chaveiro="$(openssl rand -hex 24)"

# lista de busca de chaveiros como estava (uma linha por chaveiro, entre aspas): volta no fim, em qualquer saida
anteriores=()
while IFS= read -r linha; do
  linha="${linha#*\"}"
  linha="${linha%\"*}"
  if [ -n "$linha" ]; then anteriores+=("$linha"); fi
done < <(security list-keychains -d user)
trocou_lista=0

# apaga o certificado, o chaveiro temporario e restaura a lista em qualquer saida, inclusive erro
limpar() {
  if [ "$trocou_lista" = 1 ]; then
    security list-keychains -d user -s ${anteriores[@]+"${anteriores[@]}"} >/dev/null 2>&1 || true
  fi
  rm -f "$p12"
  security delete-keychain "$chaveiro" >/dev/null 2>&1 || true
}
trap limpar EXIT
trap 'exit 1' INT TERM

printf '%s' "$ASSIST_MAC_P12_BASE64" | base64 --decode > "$p12" \
  || erro "ASSIST_MAC_P12_BASE64 nao e base64 valido"

security create-keychain -p "$senha_chaveiro" "$chaveiro" >/dev/null
security set-keychain-settings -lut 21600 "$chaveiro"
security unlock-keychain -p "$senha_chaveiro" "$chaveiro"
if ! security import "$p12" -k "$chaveiro" -P "$ASSIST_MAC_P12_SENHA" -T /usr/bin/codesign >/dev/null; then
  erro "nao importou o certificado (senha do p12 errada ou arquivo invalido)"
fi
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$senha_chaveiro" "$chaveiro" >/dev/null
security list-keychains -d user -s "$chaveiro" ${anteriores[@]+"${anteriores[@]}"}
trocou_lista=1

# Sem --preserve-metadata=entitlements de proposito: o build do Xcode traz com.apple.security.get-task-allow, e essa marca
# deixa outro processo do mesmo usuario se anexar ao app, que tem a permissao de controle do Mac. Os apps publicados ate
# hoje nao tinham entitlement nenhum (sem hardened runtime), entao nao ha o que preservar.
codesign --force --deep --sign "$esperado" --keychain "$chaveiro" "$app" \
  || erro "codesign nao assinou com o certificado da ASSIST"

requisito="$(codesign -d -r- "$app" 2>&1)" || erro "nao leu o requisito de assinatura do app"
case "$requisito" in
  *"certificate leaf = H\"$esperado\""*) ;;
  *) erro "o app nao saiu com o certificado da ASSIST (sha1 esperado $esperado)" ;;
esac

codesign --verify --deep "$app" || erro "a assinatura nao passou na conferencia (codesign --verify --deep)"

# nenhum alvo pode sair com get-task-allow: o app e os executaveis/bibliotecas dentro dele
sem_get_task_allow() {
  local alvo="$1" entitlements
  entitlements="$(codesign -d --entitlements - "$alvo" 2>&1)" \
    || erro "nao leu os entitlements de $alvo"
  case "$entitlements" in
    *get-task-allow*) erro "$alvo saiu com a marca com.apple.security.get-task-allow (marca de build de debug); outro processo poderia se anexar a ele" ;;
  esac
}

shopt -s nullglob
sem_get_task_allow "$app"
for alvo in "$app"/Contents/MacOS/* "$app"/Contents/Frameworks/*.dylib "$app"/Contents/Frameworks/*.framework; do
  sem_get_task_allow "$alvo"
done
echo "assina_mac.sh: $app assinado com o certificado da ASSIST"
