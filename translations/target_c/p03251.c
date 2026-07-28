#include<stdio.h>

int main(void){
    int n, m, x, y, x1, x2=-100, y1, y2=100;
    scanf("%d%d%d%d", &n, &m, &x, &y);
    for(int i=0; i<n; i++){
        scanf("%d", &x1);
        if(x1>x2) x2=x1;
    }
    if(x2<x) x2=x;
    for(int i=0; i<m; i++){
        scanf("%d", &y1);
        if(y1<y2) y2=y1;
    }
    if(y2>y) y2=y;
    if(x2<y2) printf("No War\n");
    else printf("War\n");
}