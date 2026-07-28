#include <stdio.h>

#define min(x, y) x<y ? x : y

int main(void){

    long n, a, b, res;
    scanf("%ld %ld %ld", &n, &a, &b);

    res = ((n/(a+b))*a);
    res += min(a, (n%(a+b)));
    printf("%ld\n", res);

    return 0;
}