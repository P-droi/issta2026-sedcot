#include<stdio.h>

int main() {
    int h1, m1, h2, m2, k, delta;
    scanf("%d %d %d %d %d", &h1, &m1, &h2, &m2, &k);
    delta = (h2 - h1)*60 + (m2 - m1) - k;
    printf("%d", delta);
}