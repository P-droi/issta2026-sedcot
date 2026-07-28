#include<stdio.h>
#include<stdlib.h>

typedef struct bridge_t {
    int a;
    int b;
} bridge;

int comp(const void *a, const void *b)
{
    return ((bridge*)a)->a - ((bridge*)b)->a;
}

int main()
{
    int n,m;
    int i;
    int mb;
    int cnt;
    bridge b[1<<17];
    scanf("%d%d", &n,&m);
    for(i=0;i<m;i++)scanf("%d%d",&(b[i].a),&(b[i].b));
    qsort(b,m,sizeof(bridge),comp);
    cnt = 0;
    mb = 0;
    for(i=0;i<m;i++){
        if(b[i].a>=mb)mb=b[i].b,cnt++;
        if(b[i].b<mb)mb=b[i].b;
    }
    printf("%d\n",cnt);
    return 0;
}

