#!/bin/sh
# Git 通过 HTTPS 推送时，从这里读取用户名和 token。
# token 只放在容器的环境变量里，不写入仓库的 .git/config。
case "$1" in
  *Username*) printf '%s\n' "${GIT_USERNAME:-x-access-token}" ;;
  *Password*) printf '%s\n' "${GITHUB_TOKEN:-}" ;;
esac
