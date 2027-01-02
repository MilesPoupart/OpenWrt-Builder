#!/bin/bash
set -eo pipefail
source "$OWRT_BUILDER/scripts/source.sh"
#=================================================
# File name: preset-terminal-tools.sh
# System Required: Linux
# Version: 1.0
# Lisence: MIT
# Author: SuLingGG
# Blog: https://mlapp.cn
#=================================================
mkdir -p files/root
pushd files/root

## Install oh-my-zsh
# Clone oh-my-zsh repository
fetch ohmyzsh/ohmyzsh ./.oh-my-zsh

# Install extra plugins
fetch zsh-users/zsh-autosuggestions ./.oh-my-zsh/custom/plugins/zsh-autosuggestions
fetch zsh-users/zsh-syntax-highlighting ./.oh-my-zsh/custom/plugins/zsh-syntax-highlighting
fetch zsh-users/zsh-completions ./.oh-my-zsh/custom/plugins/zsh-completions

# Get .zshrc dotfile
cp "$OWRT_BUILDER/scripts/.zshrc" .

popd
