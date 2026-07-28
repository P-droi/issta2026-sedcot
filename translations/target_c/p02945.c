#include <stdio.h>

int main(void){
    int A, B, M;
    scanf("%d%d", &A, &B);
    M=A-B;
    if (A+B>M) M=A+B;
    if (A*B>M) M=A*B;
    printf("%d", M);
    return 0;
}
