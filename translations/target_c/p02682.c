#include <stdio.h>
#include <string.h>

int main(void) {
    long long A, B, C, K, x;
    scanf("%lld%lld%lld%lld", &A, &B, &C, &K);
    if (K<=A) x=K;
    else if (K<=A+B) x=A;
    else x=A-(K-A-B);
    printf("%lld", x);
    return 0;
}
