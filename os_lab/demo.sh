#!/bin/bash

for i in {1..8}
do
    for j in {1..8}
    do
        if [ $(( (i + j) % 2 )) -eq 0 ]
        then
            echo -e -n "\033[47m  "
        else
            echo -e -n "\033[40m  "
        fi
    done

    echo -e "\033[0m"
done

