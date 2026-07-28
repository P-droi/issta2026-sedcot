#include <stdio.h>
int main(){
    int n,a;
    scanf("%d %d\n", &n, &a);

    int l = a;
    int r = a+n-1;

    int x;
    if(r<=0) x = r;
    else if(l>=0) x =l;
    else x = 0;

    int answer=(r+l)*(r-l+1)/2-x;

    printf("%d\n", answer);

}


