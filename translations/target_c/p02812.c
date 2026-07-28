#include <stdio.h>

int main(void) {
    int N, x, i;
    char S[100];
    scanf("%d%s", &N, S);
    x=0;
    for (i=0; i<=N-3; i++) {
        if (S[i]=='A' && S[i+1]=='B' && S[i+2]=='C') x++;
    }
    printf("%d", x);
}