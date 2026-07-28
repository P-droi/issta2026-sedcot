#include <stdio.h>
#define N 100001
typedef long long ll;

int a[N], top[N];
int main()
{
    ll sum = 0;
    int n, q, b, c;

    scanf("%d", &n);
    for(int i = 0; i < n; i++) 
    {
        scanf("%d", &a[i]);
        sum += a[i];
        top[a[i]]++;
    }

    scanf("%d", &q);
    for(int i = 0; i < q; i++) 
    {
        scanf("%d%d", &b, &c);
        top[c] += top[b];
        sum += top[b]*(c - b);
        top[b] = 0;
        printf("%lld\n", sum);
    }

    return 0;
}