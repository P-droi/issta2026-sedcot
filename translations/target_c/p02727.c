#include<stdio.h>
#include<stdlib.h>
#include<string.h>
#include<stdint.h>
#include<stdbool.h>
#include<tgmath.h>
#include<time.h>
#define ll long long
#define min(a,b) ((a)>(b)?(b):(a))
#define max(a,b) ((a)>(b)?(a):(b))
#define miin(a,b,c) min((a), min((b), (c)))
#define maax(a,b,c) max((a), max((b), (c)))

int x, y, a, b, c, p[111111], q[111111], r[333333];
ll sum = 0;

int cmp(const int *n, const int *m){
    return *m - *n;
}

main(){
    scanf("%d%d%d%d%d", &x,&y,&a,&b,&c);
    for(int i=0; i<a; i++)scanf("%d", &p[i]);
    for(int i=0; i<b; i++)scanf("%d", &q[i]);
    for(int i=0; i<c; i++)scanf("%d", &r[i]);
    qsort(p, a, 4, cmp);
    qsort(q, b, 4, cmp);
    for(int i=0; i<x; i++)r[i+c] = p[i];
    for(int i=0; i<y; i++)r[i+c+x] = q[i];
    qsort(r, x+y+c, 4, cmp);
    for(int i=0; i<x+y; i++)sum += r[i];
    printf("%lld\n", sum);
    return 0;
}