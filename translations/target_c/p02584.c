#include <stdio.h>

int main() {
    long long int X, K, D, Y;

    scanf("%lld %lld %lld", &X, &K, &D);

    if(X < 0) X = -X;
    if(D < 0) D = -D;

    Y = X / D;

    if(Y > K) X -= D * K;
    else X -= Y * D;

    K = K - Y;
    if(K % 2 != 0 && K > 0) X-= D;

    if(X < 0) X = -X;
    printf("%lld\n", X);
    return 0;
}
