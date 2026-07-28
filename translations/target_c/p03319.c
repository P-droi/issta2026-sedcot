#include <stdio.h>

int main(void){
    int n, k;
    scanf("%d %d\n", &n, &k);
    printf("%d\n", (n+k-3)/(k-1));
    return 0;
}