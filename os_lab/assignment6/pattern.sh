#!/bin/bash

echo "Enter the value of n:"
read n

# Increasing pattern
for ((i=1; i<=n; i++))
do
    for ((j=1; j<=i; j++))
    do
        echo -n "*"
    done
    echo
done

# Decreasing pattern
for ((i=n-1; i>=1; i--))
do
    for ((j=1; j<=i; j++))
    do
        echo -n "*"
    done
    echo
done

