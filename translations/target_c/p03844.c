#include <stdio.h>

int main()
{
    long long a,b;
    char op;

    scanf("%lld %c %lld",&a,&op,&b);

    printf("%lld\n",op == '+' ? a + b : a - b);
}